"""Read a pilot's roster and RAID-ledger readings into per-home daily frames or billing tables.

Readings: long format, ``ENERGY_COLS`` from the SEAR Lab RAID ledger (see
bldg-energy-upgrade-pilots ``dataspec``). One fuel is read at a time:

* ``fuel="electricity"``: rows with ``metric == "energy_kwh"`` (kWh).
* ``fuel="gas"``: rows with ``metric == "gas_ccf"`` (ccf) or ``"gas_therm"`` (therm); one unit per
  home, or the loader refuses.
* ``fuel="other_heating"`` (off by default; outside Texas): ``propane_gal`` or ``heating_oil_gal`` rows,
  one per fill-to-full delivery, read as bills (``source_type == "bill"``).

For the chosen fuel, rows whose ``source_type`` is ``bill`` are bills; all others are meter reads.

* Meter reads: ``source_id`` = the home's id. Summed to local calendar days.
* Bills: one row per bill; ``datetime_utc`` is the meter-read date that ends the period (exclusive,
  as utilities print it; best written at local noon). The period starts at the home's previous read
  date, or at ``period_start=YYYY-MM-DD`` in ``notes`` (needed for the first bill; a first bill
  without it is dropped).
* Weather rows: ``metric == "outdoor_temp_f"``, ``source_id`` = the station named in the roster's
  ``weather_station``. Averaged to local days.

Every returned frame carries its unit in ``attrs["unit"]`` and the ``estimated`` / ``simulated``
quality columns (energy from readings labelled so; see ``quality.py``).
"""
from __future__ import annotations

import re

import pandas as pd
from bldg_energy_upgrade_pilots.dataspec import ENERGY_COLS, validate_readings, validate_roster

from .billing import bills_from_daily, combine_bills
from .fuels import FUEL_METRICS, METRIC_UNIT

LOCAL_TZ = "America/Chicago"
_START = re.compile(r"period_start=(\d{4}-\d{2}-\d{2})")


def _read(roster_csv, readings_csv, tz: str, check: bool, fuel: str):
    if fuel not in FUEL_METRICS:
        raise ValueError(f"fuel must be one of {tuple(FUEL_METRICS)}, got {fuel!r}")
    if check:
        probs = validate_roster(roster_csv) + validate_readings(readings_csv)
        if probs:
            msg = "; ".join(f"row {p.row} {p.column}: {p.message}" for p in probs[:10])
            raise ValueError(f"pilot data fails the data spec ({len(probs)} problems): {msg}")
    roster = pd.read_csv(roster_csv, dtype=str)
    r = pd.read_csv(readings_csv, usecols=ENERGY_COLS, dtype={"value": "float64", "notes": str, "source_type": str},
                    keep_default_na=True)
    r["local_day"] = pd.to_datetime(r["datetime_utc"], utc=True).dt.tz_convert(tz).dt.tz_localize(None).dt.normalize()
    temps = r[r.metric == "outdoor_temp_f"].groupby(["source_id", "local_day"])["value"].mean()
    e = r[r.metric.isin(FUEL_METRICS[fuel])]
    units = e.groupby("source_id")["metric"].unique()
    mixed = [h for h, m in units.items() if len(m) > 1]
    if mixed:
        raise ValueError(f"homes {mixed} report gas as both gas_ccf and gas_therm; convert to one unit first")
    unit = {h: METRIC_UNIT[m[0]] for h, m in units.items()}
    e = e.assign(estimated=e["value"].where(e["quality"] == "estimated", 0.0),
                 simulated=e["value"].where(e["quality"] == "simulated", 0.0))
    is_bill = e.source_type.fillna("").str.lower() == "bill"
    g = e[~is_bill].groupby(["source_id", "local_day"])
    reads = pd.concat([g["value"].sum(min_count=1).rename("observed"), g["estimated"].sum(), g["simulated"].sum()], axis=1)
    return roster, e[is_bill], reads, temps, unit


def _station(temps, st) -> pd.Series:
    if st in temps.index.get_level_values(0):
        return temps.loc[st].rename("temperature")
    return pd.Series(dtype=float, name="temperature")


def load_pilot(roster_csv, readings_csv, *, tz: str = LOCAL_TZ, check: bool = True,
               fuel: str = "electricity") -> tuple[pd.DataFrame, dict]:
    """Return (roster, {home_id: daily DataFrame with observed and temperature}) for one fuel. Bills are ignored."""
    roster, _, reads, temps, unit = _read(roster_csv, readings_csv, tz, check, fuel)
    daily = {}
    for _, h in roster.iterrows():
        hid = h["home_id"]
        if hid not in reads.index.get_level_values(0):
            continue
        d = pd.concat([reads.loc[hid], _station(temps, h["weather_station"])], axis=1).sort_index()
        d.attrs["unit"] = unit[hid]
        daily[hid] = d
    return roster, daily


def _bill_table(rows: pd.DataFrame) -> pd.DataFrame:
    out, prev = [], None
    for _, b in rows.sort_values("local_day").iterrows():
        m = _START.search(b["notes"] if isinstance(b["notes"], str) else "")
        start = pd.Timestamp(m.group(1)) if m else prev
        if start is not None and pd.notna(b["value"]):
            out.append({"start": start, "end": b["local_day"], "use": float(b["value"]),
                        "estimated": float(b["estimated"]), "simulated": float(b["simulated"])})
        prev = b["local_day"]
    return pd.DataFrame(out, columns=["start", "end", "use", "estimated", "simulated"])


def load_pilot_bills(roster_csv, readings_csv, *, tz: str = LOCAL_TZ, check: bool = True,
                     fuel: str = "electricity") -> tuple[pd.DataFrame, dict, dict]:
    """Return (roster, {home_id: billing table}, {home_id: daily temperature Series}) for one fuel.

    Each home's table holds its bills and, for months no bill covers, complete calendar months of its
    meter reads. Use with :func:`bill_savings`.
    """
    roster, bill_rows, reads, temps, unit = _read(roster_csv, readings_csv, tz, check, fuel)
    homes, temperature = {}, {}
    for _, h in roster.iterrows():
        hid = h["home_id"]
        parts = []
        if hid in set(bill_rows["source_id"]):
            parts.append(_bill_table(bill_rows[bill_rows.source_id == hid]))
        if hid in reads.index.get_level_values(0):
            parts.append(bills_from_daily(reads.loc[hid]))
        parts = [p for p in parts if len(p)]
        if not parts:
            continue
        table = combine_bills(*parts)
        table.attrs["unit"] = unit[hid]
        homes[hid] = table
        temperature[hid] = _station(temps, h["weather_station"])
    return roster, homes, temperature
