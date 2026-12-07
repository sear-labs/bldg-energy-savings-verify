"""Command line: ``python -m bldg_energy_savings_verify run ROSTER READINGS [--method caltrack|degree_day|billing] [--out report.md]``.

Reads a pilot roster and RAID-ledger readings (see bldg-energy-upgrade-pilots's data spec), computes
weather-normalized savings for every home, compares treated and comparison homes, and writes a
measurement and verification report.
"""
from __future__ import annotations

import argparse
import sys

from .baseline import METHODS
from .billing import bill_savings
from .io import load_pilot, load_pilot_bills
from .program import program_savings
from .report import render_report
from .savings import home_savings


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="bldg_energy_savings_verify", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("roster")
    r.add_argument("readings")
    r.add_argument("--program", default="Pilot")
    r.add_argument("--method", choices=(*METHODS, "billing"), default="caltrack",
                   help="billing: monthly bills (and meter data aggregated to months) instead of daily data")
    r.add_argument("--exclude", nargs="*", default=[], help="home ids to leave out (reported)")
    r.add_argument("--price", type=float, help="$/kWh to value savings")
    r.add_argument("--out", help="write the report here instead of stdout")
    a = p.parse_args(argv)

    if a.method == "billing":
        roster, data, temps = load_pilot_bills(a.roster, a.readings)
    else:
        roster, data = load_pilot(a.roster, a.readings)
    homes = []
    for _, h in roster.iterrows():
        hid = h["home_id"]
        if hid not in data:
            print(f"warning: no readings for {hid}", file=sys.stderr)
            continue
        if a.method == "billing":
            homes.append(bill_savings(data[hid], temps[hid], h["install_start"], h["install_end"], home_id=hid, arm=h["arm"]))
        else:
            homes.append(home_savings(data[hid], h["install_start"], h["install_end"], home_id=hid, arm=h["arm"], method=a.method))
    res = program_savings(homes, exclude=a.exclude)
    text = render_report(a.program, homes, res, method=a.method, price_per_kwh=a.price)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"wrote {a.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
