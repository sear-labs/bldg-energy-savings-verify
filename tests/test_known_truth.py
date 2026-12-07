"""The engine is graded on simulated homes whose true savings are known.

If it cannot recover a planted saving here, it is not trusted on a real home.
The non-routine-event test is the one that matters most: every baseline passes
its fit tests, the baseline-only answer is still wrong, and only the comparison
group gets it right.
"""
import numpy as np
import pytest

from bldg_energy_savings_verify import home_savings, program_savings
from bldg_energy_savings_verify.synth import dallas_weather, simulate_fleet, simulate_home

START, END = "2024-09-01", "2024-09-30"


@pytest.mark.parametrize("method", ["degree_day", "caltrack"])
@pytest.mark.parametrize("planted", [0.0, 0.10, 0.20])
def test_recovers_a_planted_saving(method, planted):
    w = dallas_weather(seed=1)
    d = simulate_home(w, START, END, saving=planted, noise_cv=0.08, seed=7)
    r = home_savings(d, START, END, method=method)
    assert r.savings_pct == pytest.approx(100 * planted, abs=2.5)
    assert r.baseline_days >= 360 and r.reporting_days >= 360
    assert r.passes_fit, r.flags


def test_seasonal_split_follows_where_the_saving_is():
    w = dallas_weather(seed=2)
    d = simulate_home(w, START, END, saving=0.0, noise_cv=0.05, seed=3)
    winter = d.index.month.isin([12, 1, 2]) & (d.index > END)
    d.loc[winter, "observed"] *= 0.7          # a winter-only 30% saving, as gas-free heating upgrades show
    r = home_savings(d, START, END, method="degree_day")
    assert r.winter_savings_pct == pytest.approx(30, abs=3)
    assert abs(r.summer_savings_pct) < 3


@pytest.mark.parametrize("method", ["degree_day"])
def test_comparison_group_catches_a_non_routine_event(method):
    # Every home's use rises 6% from Jan 2025 (say, a rate change that ends rationing). Planted saving: 12%.
    _, homes, _truth = simulate_fleet(n_treat=15, n_comp=15, saving=0.12, nre_date="2025-01-01", nre_shift=0.06, seed=4)
    res = [home_savings(d, START, END, home_id=h, arm=arm, method=method) for h, (arm, d) in homes.items()]
    assert all(r.passes_fit for r in res), "the baselines are fine; the NRE is not a fit problem"
    pr = program_savings(res)
    assert pr.mean_pct < 9.5                      # baseline-only is biased low by the event
    assert pr.did_pct == pytest.approx(12, abs=1.5)  # the comparison group recovers the truth
    assert any("non-routine" in f for f in pr.flags)


def test_no_event_means_methods_agree_and_no_flag():
    _, homes, _ = simulate_fleet(n_treat=12, n_comp=12, saving=0.10, seed=5)
    res = [home_savings(d, START, END, home_id=h, arm=arm, method="degree_day") for h, (arm, d) in homes.items()]
    pr = program_savings(res)
    assert pr.mean_pct == pytest.approx(10, abs=1.5)
    assert pr.did_pct == pytest.approx(pr.mean_pct, abs=1.5)
    assert not any("non-routine" in f for f in pr.flags)


def test_small_noisy_pilot_is_flagged_as_inconclusive():
    # Six homes whose true savings vary widely: the Green Warriors situation.
    _, homes, _ = simulate_fleet(n_treat=6, n_comp=0, saving=0.08, saving_sd=0.10, seed=6)
    res = [home_savings(d, START, END, home_id=h, arm=arm, method="degree_day") for h, (arm, d) in homes.items()]
    pr = program_savings(res)
    if pr.p_value > 0.05:
        assert any("not distinguishable from zero" in f for f in pr.flags)
    assert pr.min_pct <= pr.median_pct <= pr.max_pct


def test_fsu_shrinks_with_bigger_savings():
    w = dallas_weather(seed=8)
    small = home_savings(simulate_home(w, START, END, saving=0.05, seed=9), START, END, method="degree_day")
    big = home_savings(simulate_home(w, START, END, saving=0.25, seed=9), START, END, method="degree_day")
    assert big.fsu < small.fsu
    assert big.passes_fsu


def test_too_little_data_is_an_error():
    w = dallas_weather(seed=10)
    d = simulate_home(w, START, END, seed=11).loc["2024-08-15":]
    with pytest.raises(ValueError):
        home_savings(d, START, END, method="degree_day")


def test_vacancy_can_be_excluded_and_is_reported():
    w = dallas_weather(seed=12)
    homes = [home_savings(simulate_home(w, START, END, saving=0.1, seed=s), START, END, home_id=f"H{s}", method="degree_day")
             for s in range(4)]
    vacant = simulate_home(w, START, END, saving=0.85, seed=99)      # a home emptied after the retrofit
    homes.append(home_savings(vacant, START, END, home_id="VACANT", method="degree_day"))
    pr = program_savings(homes, exclude=["VACANT"])
    assert pr.excluded == ["VACANT"] and pr.n_treat == 4
    assert np.isclose(pr.mean_pct, 10, atol=2.5)
