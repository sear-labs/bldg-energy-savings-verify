"""Command line: ``python -m bldg_energy_savings_verify run ROSTER READINGS [--method caltrack|degree_day] [--out report.md]``.

Reads a pilot roster and RAID-ledger readings (see bldg-energy-upgrade-pilots's data spec), computes
weather-normalized savings for every home, compares treated and comparison homes, and writes a
measurement and verification report.
"""
from __future__ import annotations

import argparse
import sys

from .baseline import METHODS
from .io import load_pilot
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
    r.add_argument("--method", choices=METHODS, default="caltrack")
    r.add_argument("--exclude", nargs="*", default=[], help="home ids to leave out (reported)")
    r.add_argument("--price", type=float, help="$/kWh to value savings")
    r.add_argument("--out", help="write the report here instead of stdout")
    a = p.parse_args(argv)

    roster, daily = load_pilot(a.roster, a.readings)
    homes = []
    for _, h in roster.iterrows():
        if h["home_id"] not in daily:
            print(f"warning: no readings for {h['home_id']}", file=sys.stderr)
            continue
        homes.append(home_savings(daily[h["home_id"]], h["install_start"], h["install_end"],
                                  home_id=h["home_id"], arm=h["arm"], method=a.method))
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
