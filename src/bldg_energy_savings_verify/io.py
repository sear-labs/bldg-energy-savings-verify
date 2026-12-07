"""Read a pilot's roster and RAID-ledger readings into per-home daily frames or billing tables.

Readings: long format, ``ENERGY_COLS`` from the SEAR Lab RAID ledger (see
bldg-energy-upgrade-pilots ``dataspec``).

* Meter rows: ``metric == "energy_kwh"``, ``source_id`` = the home's id, any
  ``source_type`` except ``bill``. Summed to local calendar days.
* Bill rows: ``metric == "energy_kwh"`` with ``source_type == "bill"``. One row
  per bill; ``datetime_utc`` is the meter-read date that ends the period
  (exclusive, as utilities print it). The period starts at the home's previous
  read date, or at ``period_start=YYYY-MM-DD`` in ``notes`` when given (needed
  for the first bill; a first bill without it is dropped).
* Weather rows: ``metric == "outdoor_temp_f"``, ``source_id`` = the station
  named in the roster's ``weather_station``. Averaged to local days.
"""
from __future__ import annotations

import re

import pandas as pd
from bldg_energy_upgrade_pilots.dataspec import ENERGY_COLS, validate_readings, validate_roster

from .billing import bills_from_daily, combine_bills

LOCAL_TZ = "America/Chicago"
_START = re.compile(r"period_start=(\d{4}-\d{2}-\d{2})")


def _read(roster_csv, readings_csv, tz: str, check: bool):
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
    is_bill = (r.metric == "energy_kwh") & (r.source_type.fillna("").str.lower() == "bill")
    kwh = r[(r.metric == "energy_kwh") & ~is_bill].groupby(["source_id", "local_day"])["value"].sum(min_count=1)
    return roster, r[is_bill], kwh, temps


def _station(temps, st) -> pd.Series:
    if st in temps.index.get_level_values(0):
        return temps.loc[st].rename("temperature")
    return pd.Series(dtype=float, name="temperature")


def load_pilot(roster_csv, readings_csv, *, tz: str = LOCAL_TZ, check: bool = True) -> tuple[pd.DataFrame, dict]:
    """Return (roster, {home_id: daily DataFrame with observed and temperature}). Bill rows are ignored."""
    roster, _, kwh, temps = _read(roster_csv, readings_csv, tz, check)
    daily = {}
    for _, h in roster.iterrows():
        hid = h["home_id"]
        if hid not in kwh.index.get_level_values(0):
            continue
        daily[hid] = pd.concat([kwh.loc[hid].rename("observed"), _station(temps, h["weather_station"])], axis=1).sort_index()
    return roster, daily


def _bill_table(rows: pd.DataFrame) -> pd.DataFrame:
    out, prev = [], None
    for _, b in rows.sort_values("local_day").iterrows():
        m = _START.search(b["notes"] if isinstance(b["notes"], str) else "")
        start = pd.Timestamp(m.group(1)) if m else prev
        if start is not None and pd.notna(b["value"]):
            out.append({"start": start, "end": b["local_day"], "kwh": float(b["value"])})
        prev = b["local_day"]
    return pd.DataFrame(out, columns=["start", "end", "kwh"])


def load_pilot_bills(roster_csv, readings_csv, *, tz: str = LOCAL_TZ, check: bool = True) -> tuple[pd.DataFrame, dict, dict]:
    """Return (roster, {home_id: billing table}, {home_id: daily temperature Series}).

    Each home's table holds its bills and, for months no bill covers, complete calendar months of its
    meter data. Use with :func:`bill_savings`.
    """
    roster, bill_rows, kwh, temps = _read(roster_csv, readings_csv, tz, check)
    homes, temperature = {}, {}
    for _, h in roster.iterrows():
        hid = h["home_id"]
        parts = []
        if hid in set(bill_rows["source_id"]):
            parts.append(_bill_table(bill_rows[bill_rows.source_id == hid]))
        if hid in kwh.index.get_level_values(0):
            parts.append(bills_from_daily(kwh.loc[hid]))
        parts = [p for p in parts if len(p)]
        if not parts:
            continue
        homes[hid] = combine_bills(*parts)
        temperature[hid] = _station(temps, h["weather_station"])
    return roster, homes, temperature
