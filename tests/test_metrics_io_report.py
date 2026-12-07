"""Fit statistics against hand calculations; ledger input; the report and command line, on synthetic data."""
import csv
import math

import numpy as np
import pytest
from bldg_energy_upgrade_pilots.dataspec import ENERGY_COLS, ROSTER_FIELDS

from bldg_energy_savings_verify import cvrmse, effective_n, fractional_savings_uncertainty, lag1_autocorrelation, nmbe
from bldg_energy_savings_verify.__main__ import main
from bldg_energy_savings_verify.io import load_pilot
from bldg_energy_savings_verify.synth import dallas_weather, simulate_home


def test_cvrmse_and_nmbe_by_hand():
    o = np.array([10.0, 12.0, 14.0, 16.0])
    p = np.array([11.0, 11.0, 15.0, 15.0])
    # residuals 1,-1... -> sum sq = 4, n - p = 2, mean = 13
    assert cvrmse(o, p, 2) == pytest.approx(math.sqrt(4 / 2) / 13)
    assert nmbe(o, p, 2) == pytest.approx(0.0)
    assert nmbe(o, p - 1, 2) == pytest.approx(4 / (2 * 13))


def test_autocorrelation_and_effective_n():
    rng = np.random.default_rng(0)
    e = np.zeros(5000)
    for i in range(1, len(e)):
        e[i] = 0.6 * e[i - 1] + rng.normal()
    assert lag1_autocorrelation(e) == pytest.approx(0.6, abs=0.03)
    assert effective_n(365, 0.56) == pytest.approx(365 * 0.44 / 1.56)
    assert effective_n(365, 0.0) == 365


def test_fsu_grows_with_autocorrelation():
    a = fractional_savings_uncertainty(0.1, 0.12, 365, 365, 0.0)
    b = fractional_savings_uncertainty(0.1, 0.12, 365, 365, 0.56)
    assert b > a
    assert math.isinf(fractional_savings_uncertainty(0.1, 0.0, 365, 365, 0.0))


def _ledger(tmp_path):
    """Two synthetic homes and one station, hourly, in the RAID ledger format."""
    w = dallas_weather(seed=3)
    homes = {"H01": ("treatment", 0.15), "H02": ("comparison", 0.0)}
    rows, seq = [], 0
    for hid, (_arm, sv) in homes.items():
        d = simulate_home(w, "2024-09-01", "2024-09-30", saving=sv, seed=int(hid[1:]))
        for day, row in d.iterrows():
            if not np.isfinite(row.observed):
                continue
            for hr in range(24):
                seq += 1
                ts = (day + np.timedelta64(hr, "h") + np.timedelta64(6, "h")).strftime("%Y-%m-%dT%H:%M:%SZ")
                rows.append({"event_id": f"e{seq}", "device_id": "meter", "seq": seq, "datetime_utc": ts, "source_type": "meter",
                                 "source_id": hid, "metric": "energy_kwh", "value": row.observed / 24, "unit": "kWh",
                                 "quality": "measured", "notes": ""})
    for day, t in w.items():
        seq += 1
        rows.append({"event_id": f"e{seq}", "device_id": "noaa", "seq": seq,
                         "datetime_utc": (day + np.timedelta64(18, "h")).strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "source_type": "weather", "source_id": "KDFW", "metric": "outdoor_temp_f", "value": t, "unit": "F",
                         "quality": "measured", "notes": "synthetic"})
    rp = tmp_path / "readings.csv"
    with open(rp, "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=ENERGY_COLS)
        wr.writeheader()
        wr.writerows(rows)
    ro = tmp_path / "roster.csv"
    with open(ro, "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=[x.name for x in ROSTER_FIELDS])
        wr.writeheader()
        for hid, (arm, _) in homes.items():
            wr.writerow({x.name: "" for x in ROSTER_FIELDS} | {
                "home_id": hid, "arm": arm, "install_start": "2024-09-01", "install_end": "2024-09-30", "measures": "attic_insulation",
                "heating_fuel": "electric_resistance", "cooling": "central_ac", "occupancy_change": "no",
                "meter_type": "smart_hourly", "weather_station": "KDFW"})
    return ro, rp


def test_ledger_round_trip(tmp_path):
    ro, rp = _ledger(tmp_path)
    _roster, daily = load_pilot(ro, rp)
    assert set(daily) == {"H01", "H02"}
    d = daily["H01"]
    assert {"observed", "temperature"} <= set(d.columns)
    assert d["observed"].dropna().gt(0).all()


def test_cli_writes_a_report(tmp_path, capsys):
    ro, rp = _ledger(tmp_path)
    out = tmp_path / "report.md"
    assert main(["run", str(ro), str(rp), "--method", "degree_day", "--price", "0.22", "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "Against the comparison group" in text and "| H01 | treatment |" in text
    assert "nan" not in text.lower().replace("n/a", "")
