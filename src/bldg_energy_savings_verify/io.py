"""Read a pilot's roster and RAID-ledger readings into one daily frame per home.

Readings: long format, ``ENERGY_COLS`` from the SEAR Lab RAID ledger (see
bldg-energy-upgrade-pilots ``dataspec``). Meter rows have ``metric == "energy_kwh"``
and ``source_id`` = the home's id; weather rows have ``metric ==
"outdoor_temp_f"`` and ``source_id`` = the station named in the roster's
``weather_station``. Readings are summed (kWh) or averaged (temperature) to
local calendar days.
"""
from __future__ import annotations

import pandas as pd
from bldg_energy_upgrade_pilots.dataspec import ENERGY_COLS, validate_readings, validate_roster

LOCAL_TZ = "America/Chicago"


def load_pilot(roster_csv, readings_csv, *, tz: str = LOCAL_TZ, check: bool = True) -> tuple[pd.DataFrame, dict]:
    """Return (roster, {home_id: daily DataFrame with observed and temperature})."""
    if check:
        probs = validate_roster(roster_csv) + validate_readings(readings_csv)
        if probs:
            msg = "; ".join(f"row {p.row} {p.column}: {p.message}" for p in probs[:10])
            raise ValueError(f"pilot data fails the data spec ({len(probs)} problems): {msg}")
    roster = pd.read_csv(roster_csv, dtype=str)
    r = pd.read_csv(readings_csv, usecols=ENERGY_COLS, dtype={"value": "float64"}, keep_default_na=True)
    r["local_day"] = pd.to_datetime(r["datetime_utc"], utc=True).dt.tz_convert(tz).dt.tz_localize(None).dt.normalize()
    temps = (r[r.metric == "outdoor_temp_f"].groupby(["source_id", "local_day"])["value"].mean())
    kwh = (r[r.metric == "energy_kwh"].groupby(["source_id", "local_day"])["value"].sum(min_count=1))
    daily = {}
    for _, h in roster.iterrows():
        hid, st = h["home_id"], h["weather_station"]
        if hid not in kwh.index.get_level_values(0):
            continue
        k = kwh.loc[hid].rename("observed")
        t = temps.loc[st].rename("temperature") if st in temps.index.get_level_values(0) else pd.Series(dtype=float, name="temperature")
        daily[hid] = pd.concat([k, t], axis=1).sort_index()
    return roster, daily
