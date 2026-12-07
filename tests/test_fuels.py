"""Gas and total energy: gas bills or daily gas reads in their own units, and electricity plus gas in kWh-equivalent."""
import csv
from itertools import pairwise

import numpy as np
import pandas as pd
import pytest
from bldg_energy_upgrade_pilots.dataspec import ENERGY_COLS, ROSTER_FIELDS

from bldg_energy_savings_verify import (
    bill_savings,
    bills_from_daily,
    home_savings,
    kwh_equivalent_factor,
    load_defaults,
    total_energy_savings,
)
from bldg_energy_savings_verify.__main__ import main
from bldg_energy_savings_verify.io import load_pilot, load_pilot_bills
from bldg_energy_savings_verify.synth import dallas_weather, simulate_home

INSTALL = ("2024-08-01", "2024-09-30")


def _gas_home(w, saving, seed, **kw):
    """A gas-heated home in ccf/day: water heating all year, space heating below the balance point, no cooling."""
    rng = np.random.default_rng(seed)
    return simulate_home(w, *INSTALL, saving=saving, base_kwh=kw.get("base", rng.uniform(0.6, 1.4)), cooling_slope=0.0,
                         heating_slope=kw.get("heat", rng.uniform(0.15, 0.35)), th=kw.get("th", 60.0), seed=seed)


def _bills(daily, start, end, seed=0):
    rng = np.random.default_rng(seed)
    reads = [pd.Timestamp(start)]
    while reads[-1] < pd.Timestamp(end):
        reads.append(reads[-1] + pd.Timedelta(days=int(rng.integers(27, 35))))
    rows = []
    for s, e in pairwise(reads):
        chunk = daily.loc[s: e - pd.Timedelta(days=1), "observed"]
        if e <= pd.Timestamp(end) and chunk.notna().all():
            rows.append({"start": s, "end": e, "use": float(chunk.sum())})
    return pd.DataFrame(rows)


def test_conversion_factors():
    s = load_defaults()
    assert kwh_equivalent_factor("kWh") == 1.0
    assert kwh_equivalent_factor("therm") == pytest.approx(29.3071, abs=1e-4)
    assert kwh_equivalent_factor("ccf") == pytest.approx(s["gas_kwh_per_ccf"])
    assert kwh_equivalent_factor("ccf", {"gas_kwh_per_ccf": 31.0}) == 31.0     # a utility's own heat content
    with pytest.raises(ValueError):
        kwh_equivalent_factor("gallons")


@pytest.mark.parametrize("saving", [0.0, 0.15])
def test_gas_bills_recover_planted_saving(saving):
    errs = []
    for i in range(12):
        w = dallas_weather(seed=200 + i)
        d = _gas_home(w, saving, seed=i)
        r = bill_savings(_bills(d, "2023-01-03", "2025-12-01", seed=i), w, *INSTALL, home_id=f"G{i}", unit="ccf")
        assert r.unit == "ccf" and r.method == "billing" and r.passes_fit
        errs.append((r.savings_pct, r.winter_savings_pct))
    e = np.array(errs) - 100 * saving
    assert abs(e[:, 0].mean()) < 1.5
    assert abs(e[:, 1].mean()) < 2.0
    assert np.abs(e[:, 0]).max() < 6.0


@pytest.mark.parametrize("method", ["degree_day", "caltrack"])
def test_daily_gas_reads(method):
    w = dallas_weather(seed=7)
    d = _gas_home(w, 0.15, seed=7, base=1.0, heat=0.3)
    r = home_savings(d, *INSTALL, method=method, fuel="gas")
    assert r.unit == "ccf"
    assert r.savings_pct == pytest.approx(15, abs=3.0)
    assert r.winter_savings_pct == pytest.approx(15, abs=4.0)


def test_total_energy_combines_fuels_in_kwh_equivalent():
    w = dallas_weather(seed=9)
    elec = simulate_home(w, *INSTALL, saving=0.10, seed=9)
    gas = _gas_home(w, 0.20, seed=10, base=1.0, heat=0.3)
    re = bill_savings(bills_from_daily(elec), w, *INSTALL, home_id="H1")
    rg = bill_savings(bills_from_daily(gas), w, *INSTALL, home_id="H1", unit="ccf")
    k = load_defaults()["gas_kwh_per_ccf"]
    t = total_energy_savings([re, rg])
    p = re.predicted_kwh + k * rg.predicted_kwh
    o = re.observed_kwh + k * rg.observed_kwh
    assert t.unit == "kWh-eq" and t.home_id == "H1"
    assert t.savings_pct == pytest.approx(100 * (p - o) / p)                   # exact arithmetic
    wp = re.season_totals["winter"][0] + k * rg.season_totals["winter"][0]
    wo = re.season_totals["winter"][1] + k * rg.season_totals["winter"][1]
    assert t.winter_savings_pct == pytest.approx(100 * (wp - wo) / wp)
    assert 10 < t.savings_pct < 20                                              # between the two fuels' savings
    ue, ug = re.fsu * abs(re.savings_kwh), rg.fsu * abs(rg.savings_kwh) * k     # independent uncertainties add in quadrature
    assert t.fsu == pytest.approx(np.hypot(ue, ug) / abs(t.savings_kwh))
    assert total_energy_savings([re]).savings_pct == pytest.approx(re.savings_pct)   # an all-electric home
    with pytest.raises(ValueError, match="same home"):
        total_energy_savings([re, rg.__class__(**{**rg.as_dict(), "home_id": "H2"})])


def _row(seq, ts, source_type, source_id, metric, value, unit, notes=""):
    return {"event_id": f"e{seq}", "device_id": source_type, "seq": seq, "datetime_utc": ts, "source_type": source_type,
            "source_id": source_id, "metric": metric, "value": value, "unit": unit, "quality": "measured", "notes": notes}


def _ledger(tmp_path, gas_metric="gas_ccf"):
    """H1: daily electricity and monthly gas bills. H2: all-electric. One station."""
    w = dallas_weather(seed=41)
    rows, seq = [], 0
    for hid, sv in (("H1", 0.12), ("H2", 0.08)):
        e = simulate_home(w, *INSTALL, saving=sv, seed=int(hid[1]))
        for day, v in e["observed"].items():
            if np.isfinite(v):
                seq += 1
                rows.append(_row(seq, (day + pd.Timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%SZ"), "meter", hid, "energy_kwh", v, "kWh"))
    g = _gas_home(w, 0.20, seed=41, base=1.0, heat=0.3)
    for i, b in enumerate(_bills(g, "2023-01-05", "2025-12-01", seed=41).itertuples()):
        seq += 1
        val = b.use if gas_metric == "gas_ccf" else b.use * 1.037
        rows.append(_row(seq, (b.end + pd.Timedelta(hours=17)).strftime("%Y-%m-%dT%H:%M:%SZ"), "bill", "H1", gas_metric, val,
                         "ccf" if gas_metric == "gas_ccf" else "therm", f"period_start={b.start:%Y-%m-%d}" if i == 0 else ""))
    for day, t in w.items():
        seq += 1
        rows.append(_row(seq, (day + pd.Timedelta(hours=18)).strftime("%Y-%m-%dT%H:%M:%SZ"), "weather", "KDFW", "outdoor_temp_f", t, "F"))
    readings = tmp_path / "readings.csv"
    with open(readings, "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=ENERGY_COLS); wr.writeheader(); wr.writerows(rows)
    roster = tmp_path / "roster.csv"
    with open(roster, "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=[x.name for x in ROSTER_FIELDS]); wr.writeheader()
        for hid, fuel in (("H1", "gas"), ("H2", "electric_resistance")):
            wr.writerow({"home_id": hid, "arm": "treatment", "wave": "1", "install_start": INSTALL[0], "install_end": INSTALL[1],
                         "measures": "attic_insulation", "heating_fuel": fuel, "cooling": "central_ac", "floor_area_sqft": "1200",
                         "occupancy_change": "no", "meter_type": "smart_15min", "weather_station": "KDFW"})
    return roster, readings


def test_ledger_reads_each_fuel(tmp_path):
    roster, readings = _ledger(tmp_path)
    _, gas, _ = load_pilot_bills(roster, readings, fuel="gas")
    assert set(gas) == {"H1"} and gas["H1"].attrs["unit"] == "ccf" and len(gas["H1"]) >= 30
    _, elec, _ = load_pilot_bills(roster, readings)                               # default: electricity, gas rows ignored
    assert set(elec) == {"H1", "H2"} and elec["H1"].attrs["unit"] == "kWh"
    assert elec["H1"]["use"].median() > 200                                      # monthly kWh, not ccf
    _, daily = load_pilot(roster, readings)
    assert daily["H1"].attrs["unit"] == "kWh"
    (tmp_path / "therm").mkdir()
    roster2, readings2 = _ledger(tmp_path / "therm", gas_metric="gas_therm")
    _, gt, _ = load_pilot_bills(roster2, readings2, fuel="gas")
    assert gt["H1"].attrs["unit"] == "therm"


def test_mixed_gas_units_for_one_home_are_refused(tmp_path):
    roster, readings = _ledger(tmp_path)
    with open(readings, "a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=ENERGY_COLS).writerow(_row(999999, "2025-11-20T17:00:00Z", "bill", "H1", "gas_therm", 40.0, "therm"))
    with pytest.raises(ValueError, match="both gas_ccf and gas_therm"):
        load_pilot_bills(roster, readings, fuel="gas")


def test_cli_gas_and_total(tmp_path):
    roster, readings = _ledger(tmp_path)
    out = tmp_path / "gas.md"
    assert main(["run", str(roster), str(readings), "--method", "billing", "--fuel", "gas", "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "ccf" in text and "| H1 |" in text and "| H2 |" not in text          # H2 has no gas
    out = tmp_path / "total.md"
    assert main(["run", str(roster), str(readings), "--method", "degree_day", "--gas-method", "billing",
                 "--fuel", "total", "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "kWh-eq" in text and "| H1 |" in text and "| H2 |" in text           # an all-electric home's total is its electricity


def test_gas_zero_use_days_are_data_not_gaps():
    """A gas home with no water heater on gas reads zero all summer. OpenEEmeter must be told it is gas, or it
    treats those zeros as missing meter data and disqualifies the baseline."""
    w = dallas_weather(seed=7)
    d = simulate_home(w, *INSTALL, saving=0.15, base_kwh=0.0, cooling_slope=0.0, heating_slope=0.3, th=60, noise_cv=0.0, seed=7)
    d["observed"] = d["observed"].clip(lower=0)
    assert (d["observed"] == 0).sum() > 300
    gas = home_savings(d, *INSTALL, method="caltrack", fuel="gas")
    as_elec = home_savings(d, *INSTALL, method="caltrack", fuel="electricity")
    assert not any("missing" in f for f in gas.flags)
    assert any("missing" in f for f in as_elec.flags)
