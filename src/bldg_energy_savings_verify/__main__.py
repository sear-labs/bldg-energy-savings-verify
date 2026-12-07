"""Command line: ``python -m bldg_energy_savings_verify run ROSTER READINGS [--method caltrack|degree_day|billing]
[--fuel electricity|gas|total] [--out report.md]``.

Reads a pilot roster and RAID-ledger readings (see bldg-energy-upgrade-pilots's data spec), computes
weather-normalized savings for every home, compares treated and comparison homes, and writes a
measurement and verification report. ``--fuel total`` measures electricity and gas separately and adds
them in kWh-equivalent; gas uses ``--gas-method`` (default ``billing``, since gas usually comes as bills).
"""
from __future__ import annotations

import argparse
import sys

from .baseline import METHODS
from .billing import bill_savings
from .fuels import total_energy_savings
from .io import load_pilot, load_pilot_bills
from .program import program_savings
from .report import render_report
from .savings import home_savings

ALL_METHODS = (*METHODS, "billing")


def _run_fuel(a, fuel: str, method: str, settings: dict, warn: bool):
    """Results for one fuel: {home_id: HomeResult}, in roster order."""
    if method == "billing":
        roster, data, temps = load_pilot_bills(a.roster, a.readings, fuel=fuel)
    else:
        roster, data = load_pilot(a.roster, a.readings, fuel=fuel)
    out = {}
    for _, h in roster.iterrows():
        hid = h["home_id"]
        if hid not in data:
            if warn:
                print(f"warning: no {fuel} readings for {hid}", file=sys.stderr)
            continue
        if method == "billing":
            out[hid] = bill_savings(data[hid], temps[hid], h["install_start"], h["install_end"], home_id=hid,
                                    arm=h["arm"], settings=settings)
        else:
            out[hid] = home_savings(data[hid], h["install_start"], h["install_end"], home_id=hid, arm=h["arm"],
                                    method=method, settings=settings, fuel=fuel)
    return roster, out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="bldg_energy_savings_verify", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("roster")
    r.add_argument("readings")
    r.add_argument("--program", default="Pilot")
    r.add_argument("--method", choices=ALL_METHODS, default="caltrack",
                   help="billing: monthly bills (and meter data aggregated to months) instead of daily data")
    r.add_argument("--fuel", choices=("electricity", "gas", "total", "other_heating"), default="electricity",
                   help="other_heating: propane or heating oil delivered to a tank (off by default; outside Texas)")
    r.add_argument("--gas-method", choices=ALL_METHODS, default="billing",
                   help="method for gas (and tank fuels) with --fuel total")
    r.add_argument("--gas-kwh-per-ccf", type=float, help="heat content for total energy (default in defaults.json)")
    r.add_argument("--exclude", nargs="*", default=[], help="home ids to leave out (reported)")
    r.add_argument("--price", type=float, help="$ per unit of the fuel measured ($/kWh, $/ccf); not used with --fuel total")
    r.add_argument("--out", help="write the report here instead of stdout")
    a = p.parse_args(argv)

    settings = {"gas_kwh_per_ccf": a.gas_kwh_per_ccf} if a.gas_kwh_per_ccf else {}
    if a.fuel == "total":
        roster, elec = _run_fuel(a, "electricity", a.method, settings, warn=True)
        others = [_run_fuel(a, f, a.gas_method, settings, warn=False)[1] for f in ("gas", "other_heating")]
        fuels = [elec, *others]                                            # a home without gas is all-electric
        homes = [total_energy_savings([f[h] for f in fuels if h in f], settings)
                 for h in roster["home_id"] if any(h in f for f in fuels)]
    else:
        _, res_by_home = _run_fuel(a, a.fuel, a.method, settings, warn=True)
        homes = list(res_by_home.values())
    res = program_savings(homes, exclude=a.exclude, settings=settings)
    text = render_report(a.program, homes, res, method=a.method, price_per_kwh=a.price, fuel=a.fuel,
                         gas_method=a.gas_method, settings=settings)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"wrote {a.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
