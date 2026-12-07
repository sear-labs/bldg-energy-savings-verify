"""Data quality travels with the result: estimated or simulated readings are counted and labelled, never called measured.
Also the off-by-default heating fuels delivered to a tank (propane, heating oil) for users outside Texas."""
import csv

import numpy as np
import pandas as pd
import pytest
from bldg_energy_upgrade_pilots.dataspec import ENERGY_COLS, ROSTER_FIELDS

from bldg_energy_savings_verify import (bill_savings, bills_from_daily, home_savings, kwh_equivalent_factor,
                                        program_savings, render_report, total_energy_savings)
from bldg_energy_savings_verify.__main__ import main
from bldg_energy_savings_verify.io import load_pilot, load_pilot_bills
from bldg_energy_savings_verify.synth import dallas_weather, simulate_home

INSTALL = ("2024-08-01", "2024-09-30")


def _labelled(est_frac=0.0, seed=1):
    """A simulated home relabelled as metered, with a share of each day's use marked estimated."""
    w = dallas_weather(seed=seed)
    d = simulate_home(w, *INSTALL, saving=0.12, seed=seed).drop(columns="simulated")
    d["estimated"] = d["observed"] * est_frac
    d["simulated"] = 0.0
    return w, d


def test_unlabelled_frames_say_so():
    w = dallas_weather(seed=1)
    d = simulate_home(w, *INSTALL, saving=0.12, seed=1)[["observed", "temperature"]]
    r = home_savings(d, *INSTALL, method="degree_day")
    assert r.quality == "unlabelled" and np.isnan(r.estimated_share)


def test_synthetic_homes_are_simulated():
    w = dallas_weather(seed=1)
    r = home_savings(simulate_home(w, *INSTALL, saving=0.12, seed=1), *INSTALL, method="degree_day")
    assert r.quality == "simulated" and r.simulated_share == pytest.approx(1.0)


@pytest.mark.parametrize("frac, label", [(0.0, "measured"), (0.02, "measured"), (0.10, "estimated")])
def test_estimated_share_sets_the_label(frac, label):
    _, d = _labelled(frac)
    r = home_savings(d, *INSTALL, method="degree_day")
    assert r.quality == label
    assert r.estimated_share == pytest.approx(frac, abs=1e-9)


def test_bills_carry_quality():
    w, d = _labelled(0.0, seed=3)
    b = bills_from_daily(d)
    assert {"estimated", "simulated"} <= set(b.columns)
    i = b.index[(b["start"] >= pd.Timestamp("2024-01-01"))][0]                 # one estimated utility read
    b.loc[i, "estimated"] = b.loc[i, "use"]
    r = bill_savings(b, w, *INSTALL)
    assert 0.03 < r.estimated_share < 0.15
    assert r.quality == ("estimated" if r.estimated_share > 0.05 else "measured")


def test_total_and_program_take_the_weakest_label():
    w, good = _labelled(0.0, seed=4)
    _, weak = _labelled(0.10, seed=5)
    a = home_savings(good, *INSTALL, method="degree_day", home_id="A")
    b = home_savings(weak, *INSTALL, method="degree_day", home_id="B")
    g = home_savings(weak.assign(observed=weak.observed / 20, estimated=weak.estimated / 20), *INSTALL,
                     method="degree_day", fuel="gas", home_id="A")
    t = total_energy_savings([a, g])
    assert t.quality == "estimated" and t.estimated_share == pytest.approx(0.10, abs=1e-9)
    res = program_savings([a, b])
    assert res.quality == "estimated"
    assert any("estimated" in f for f in res.flags)
    text = render_report("Q", [a, b], res, method="degree_day")
    assert "All savings are labelled measured" not in text
    assert "estimated" in text and "| A |" in text


def _row(seq, ts, st, sid, metric, value, unit, quality="measured", notes=""):
    return {"event_id": f"e{seq}", "device_id": st, "seq": seq, "datetime_utc": ts, "source_type": st, "source_id": sid,
            "metric": metric, "value": value, "unit": unit, "quality": quality, "notes": notes}


def _write(tmp_path, rows, homes):
    readings = tmp_path / "readings.csv"
    with open(readings, "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=ENERGY_COLS); wr.writeheader(); wr.writerows(rows)
    roster = tmp_path / "roster.csv"
    with open(roster, "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=[x.name for x in ROSTER_FIELDS]); wr.writeheader()
        for hid, fuel in homes:
            wr.writerow({"home_id": hid, "arm": "treatment", "wave": "1", "install_start": INSTALL[0], "install_end": INSTALL[1],
                         "measures": "attic_insulation", "heating_fuel": fuel, "cooling": "central_ac", "floor_area_sqft": "1200",
                         "occupancy_change": "no", "meter_type": "smart_15min", "weather_station": "KDFW"})
    return roster, readings


def _weather_rows(w, seq):
    rows = []
    for day, t in w.items():
        seq += 1
        rows.append(_row(seq, (day + pd.Timedelta(hours=18)).strftime("%Y-%m-%dT%H:%M:%SZ"), "weather", "KDFW",
                         "outdoor_temp_f", t, "F"))
    return rows, seq


def test_ledger_quality_reaches_the_result(tmp_path):
    w = dallas_weather(seed=6)
    d = simulate_home(w, *INSTALL, saving=0.12, seed=6)
    rows, seq = [], 0
    for day, v in d["observed"].items():
        if np.isfinite(v):
            seq += 1    # the utility estimated a winter month of the baseline (about 10% of the use)
            q = "estimated" if pd.Timestamp("2024-01-01") <= day < pd.Timestamp("2024-02-01") else "measured"
            rows.append(_row(seq, (day + pd.Timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%SZ"), "meter", "H1",
                             "energy_kwh", v, "kWh", q))
    wr, seq = _weather_rows(w, seq)
    roster, readings = _write(tmp_path, rows + wr, [("H1", "electric_resistance")])
    _, daily = load_pilot(roster, readings)
    assert daily["H1"].loc["2024-01-15", "estimated"] == pytest.approx(daily["H1"].loc["2024-01-15", "observed"])
    r = home_savings(daily["H1"], *INSTALL, method="degree_day")
    assert r.quality == "measured" and 0.03 < r.estimated_share < 0.06        # one month in two years of data
    _, bills, temps = load_pilot_bills(roster, readings)
    rb = bill_savings(bills["H1"], temps["H1"], *INSTALL)
    assert rb.estimated_share == pytest.approx(r.estimated_share, rel=0.2)


def test_tank_heating_fuel_is_one_option(tmp_path):
    """Outside Texas: propane or heating oil delivered to a tank, one row per fill-to-full delivery."""
    assert kwh_equivalent_factor("gal-propane") == pytest.approx(26.80, abs=0.01)
    assert kwh_equivalent_factor("gal-oil") == pytest.approx(40.59, abs=0.01)
    w = dallas_weather(seed=8)
    oil = simulate_home(w, *INSTALL, saving=0.15, base_kwh=0.2, cooling_slope=0.0, heating_slope=0.12, th=60, seed=8)
    reads = pd.date_range("2023-01-10", "2025-12-01", freq="45D")
    rows, seq = [], 0
    for i, (s, e) in enumerate(zip(reads[:-1], reads[1:])):
        chunk = oil.loc[s: e - pd.Timedelta(days=1), "observed"]
        if chunk.notna().all():
            seq += 1
            rows.append(_row(seq, (e + pd.Timedelta(hours=17)).strftime("%Y-%m-%dT%H:%M:%SZ"), "bill", "H1", "heating_oil_gal",
                             float(chunk.sum()), "gal", notes=f"period_start={s:%Y-%m-%d}"))
    wr, seq = _weather_rows(w, seq)
    roster, readings = _write(tmp_path, rows + wr, [("H1", "other")])
    _, tanks, temps = load_pilot_bills(roster, readings, fuel="other_heating")
    assert tanks["H1"].attrs["unit"] == "gal-oil"
    r = bill_savings(tanks["H1"], temps["H1"], *INSTALL)
    assert r.unit == "gal-oil" and r.savings_pct == pytest.approx(15, abs=4.0)
    out = tmp_path / "oil.md"
    assert main(["run", str(roster), str(readings), "--method", "billing", "--fuel", "other_heating", "--out", str(out)]) == 0
    assert "gal-oil" in out.read_text(encoding="utf-8")
    _, elec, _ = load_pilot_bills(roster, readings)                              # off by default: not electricity
    assert elec == {}
