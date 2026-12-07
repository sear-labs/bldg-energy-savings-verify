"""Billing-period baselines: monthly utility bills, alone or joined to smart-meter data, graded on known truth."""
import csv
from itertools import pairwise

import numpy as np
import pandas as pd
import pytest
from bldg_energy_upgrade_pilots.dataspec import ENERGY_COLS, ROSTER_FIELDS

from bldg_energy_savings_verify import bill_savings, bills_from_daily, combine_bills, home_savings
from bldg_energy_savings_verify.__main__ import main
from bldg_energy_savings_verify.billing import period_degree_days
from bldg_energy_savings_verify.io import load_pilot, load_pilot_bills
from bldg_energy_savings_verify.synth import dallas_weather, simulate_home

INSTALL = ("2024-08-01", "2024-09-30")


def _bills(daily: pd.DataFrame, start, end, seed=0) -> pd.DataFrame:
    """Meter-read-to-meter-read bills of 27 to 34 days, as a utility issues them (end = next read date)."""
    rng = np.random.default_rng(seed)
    reads = [pd.Timestamp(start)]
    while reads[-1] < pd.Timestamp(end):
        reads.append(reads[-1] + pd.Timedelta(days=int(rng.integers(27, 35))))
    rows = []
    for s, e in pairwise(reads):
        chunk = daily.loc[s: e - pd.Timedelta(days=1), "observed"]
        if e <= pd.Timestamp(end) and chunk.notna().all():
            rows.append({"start": s, "end": e, "kwh": float(chunk.sum())})
    return pd.DataFrame(rows)


def test_period_degree_days_by_hand():
    t = pd.Series([80.0, 60.0, 70.0], index=pd.date_range("2024-07-01", periods=3))
    s, e = [pd.Timestamp("2024-07-01")], [pd.Timestamp("2024-07-03")]      # end is exclusive: two days
    assert period_degree_days(t, s, e, 70, "cooling")[0] == pytest.approx(5.0)   # (10 + 0) / 2
    assert period_degree_days(t, s, e, 65, "heating")[0] == pytest.approx(2.5)   # (0 + 5) / 2


def test_bills_from_daily_keeps_complete_months_only():
    idx = pd.date_range("2024-01-15", "2024-04-30", freq="D")
    d = pd.DataFrame({"observed": 1.0}, index=idx)
    d.loc["2024-03-10", "observed"] = np.nan
    b = bills_from_daily(d)
    assert list(b["start"].dt.strftime("%Y-%m")) == ["2024-02", "2024-04"]      # Jan partial, Mar has a gap
    assert list(b["use"]) == [29.0, 30.0]
    assert (b["end"] - b["start"]).dt.days.tolist() == [29, 30]


def test_combine_bills_prefers_the_first_table():
    a = pd.DataFrame({"start": pd.to_datetime(["2024-01-05"]), "end": pd.to_datetime(["2024-02-04"]), "kwh": [300.0]})
    b = pd.DataFrame({"start": pd.to_datetime(["2024-01-01", "2024-02-04"]), "end": pd.to_datetime(["2024-02-01", "2024-03-01"]),
                      "kwh": [999.0, 280.0]})
    c = combine_bills(a, b)
    assert list(c["use"]) == [300.0, 280.0]                                     # the overlapping meter month is dropped


@pytest.mark.parametrize("saving", [0.0, 0.12, 0.25])
def test_bills_alone_recover_planted_saving(saving):
    """Twelve bills are a small sample: one home's estimate carries noise (about 1.5 points a year, 2.5 a
    season, on these simulated homes). So the test grades bias across a fleet, and bounds each home."""
    errs = []
    for i in range(20):
        w = dallas_weather(seed=100 + i)
        rng = np.random.default_rng(i)
        d = simulate_home(w, *INSTALL, saving=saving, base_kwh=rng.uniform(9, 20), cooling_slope=rng.uniform(0.5, 1.3),
                          heating_slope=rng.uniform(0.2, 1.1), seed=i)
        r = bill_savings(_bills(d, "2023-01-03", "2025-12-01", seed=i), w, *INSTALL, home_id=f"B{i}")
        assert r.method == "billing" and r.passes_fit and r.baseline_days >= 330
        errs.append((r.savings_pct, r.winter_savings_pct, r.summer_savings_pct))
    e = np.array(errs) - 100 * saving
    assert abs(e[:, 0].mean()) < 1.0                       # unbiased over the year
    assert np.all(np.abs(e[:, 1:].mean(axis=0)) < 2.0)     # and by season
    assert np.abs(e[:, 0]).max() < 5.0                     # no home far off


def test_winter_bills_rescue_a_warm_season_meter_baseline():
    """The Green Warriors shape: bills before the work, a smart meter installed in spring, the retrofit in late summer.

    The daily method sees only the warm months before installation and must extrapolate into winter. Joining the
    bills to the meter data puts the previous winter into the baseline.
    """
    w = dallas_weather(seed=21)
    d = simulate_home(w, *INSTALL, saving=0.12, heating_slope=1.2, th=58, seed=8)
    meter = d.loc["2024-04-08":]
    bills = _bills(d, "2023-05-02", "2024-04-08", seed=8)
    daily_only = home_savings(meter, *INSTALL, method="degree_day")
    joined = bill_savings(combine_bills(bills, bills_from_daily(meter)), w, *INSTALL, home_id="G1")
    assert any("baseline has" in f for f in daily_only.flags)                    # short daily baseline is flagged
    assert joined.winter_savings_pct == pytest.approx(12, abs=3.0)
    assert abs(joined.winter_savings_pct - 12) < abs(daily_only.winter_savings_pct - 12)
    assert joined.savings_pct == pytest.approx(12, abs=2.0)


def test_too_few_bills_raise_and_short_baselines_flag():
    w = dallas_weather(seed=2)
    d = simulate_home(w, *INSTALL, saving=0.1, seed=2)
    with pytest.raises(ValueError, match="billing periods"):
        bill_savings(_bills(d, "2024-04-01", "2025-09-01"), w, *INSTALL)
    r = bill_savings(_bills(d, "2023-12-01", "2025-09-01"), w, *INSTALL)
    assert any("baseline has" in f for f in r.flags)


def test_reporting_temperatures_outside_the_baseline_are_flagged():
    w = dallas_weather(seed=21)
    d = simulate_home(w, *INSTALL, saving=0.1, seed=3)
    bills = bills_from_daily(d.loc["2024-02-01":])                              # baseline Feb-Jul only
    r = bill_savings(bills, w, *INSTALL, settings={"min_baseline_periods": 5})
    assert any("outside the baseline's temperature range" in f for f in r.flags)


def _row(seq, ts, source_type, source_id, metric, value, notes=""):
    return {"event_id": f"e{seq}", "device_id": source_type, "seq": seq, "datetime_utc": ts, "source_type": source_type,
            "source_id": source_id, "metric": metric, "value": value, "unit": "kWh" if metric == "energy_kwh" else "F",
            "quality": "measured", "notes": notes}


def _mixed_ledger(tmp_path):
    """One home: bills before a spring meter install, daily meter reads after. One weather station."""
    w = dallas_weather(seed=31)
    d = simulate_home(w, *INSTALL, saving=0.15, seed=31)
    bills = _bills(d, "2023-05-02", "2024-04-08", seed=31)
    rows, seq = [], 0
    for i, b in enumerate(bills.itertuples()):
        seq += 1   # read date written at local noon (17:00Z or 18:00Z); the first bill states its start in notes
        rows.append(_row(seq, (b.end + pd.Timedelta(hours=17)).strftime("%Y-%m-%dT%H:%M:%SZ"), "bill", "H1", "energy_kwh",
                         b.kwh, f"period_start={b.start:%Y-%m-%d}" if i == 0 else ""))
    for day, v in d.loc["2024-04-08":, "observed"].items():
        if np.isfinite(v):
            seq += 1
            rows.append(_row(seq, (day + pd.Timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%SZ"), "meter", "H1", "energy_kwh", v))
    for day, t in w.items():
        seq += 1
        rows.append(_row(seq, (day + pd.Timedelta(hours=18)).strftime("%Y-%m-%dT%H:%M:%SZ"), "weather", "KDFW", "outdoor_temp_f", t))
    readings = tmp_path / "readings.csv"
    with open(readings, "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=ENERGY_COLS); wr.writeheader(); wr.writerows(rows)
    roster = tmp_path / "roster.csv"
    with open(roster, "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=[x.name for x in ROSTER_FIELDS]); wr.writeheader()
        wr.writerow({"home_id": "H1", "arm": "treatment", "wave": "1", "install_start": INSTALL[0], "install_end": INSTALL[1],
                     "measures": "attic_insulation", "heating_fuel": "electric_resistance", "cooling": "central_ac",
                     "floor_area_sqft": "1200", "occupancy_change": "no", "meter_type": "monthly_bill", "weather_station": "KDFW"})
    return roster, readings, bills


def test_ledger_bills_join_meter_reads(tmp_path):
    roster, readings, bills = _mixed_ledger(tmp_path)
    _, homes, temps = load_pilot_bills(roster, readings)
    b = homes["H1"]
    got = b[b["end"] <= pd.Timestamp("2024-04-08")]
    assert len(got) == len(bills)                                               # every bill period recovered
    assert np.allclose(got["use"].to_numpy(), bills["kwh"].to_numpy())
    assert list(got["start"]) == list(bills["start"])                           # starts: notes, then the previous read
    assert (b["start"] >= pd.Timestamp("2024-05-01")).sum() >= 15               # meter months follow
    assert len(temps["H1"]) > 900
    _, daily = load_pilot(roster, readings)                                     # the daily loader ignores bill rows
    assert daily["H1"]["observed"].first_valid_index() >= pd.Timestamp("2024-04-08")


def test_cli_billing_method(tmp_path):
    roster, readings, _ = _mixed_ledger(tmp_path)
    out = tmp_path / "report.md"
    assert main(["run", str(roster), str(readings), "--method", "billing", "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "billing-period baseline" in text and "| H1 | treatment |" in text
