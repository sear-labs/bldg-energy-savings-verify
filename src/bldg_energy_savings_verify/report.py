"""A short measurement and verification report (Markdown). Every number is computed, none typed."""
from __future__ import annotations

import math

from .program import ProgramResult
from .savings import HomeResult, load_defaults


def _f(x, fmt="{:.1f}"):
    return "n/a" if x is None or (isinstance(x, float) and not math.isfinite(x)) else fmt.format(x)


def render_report(program: str, homes: list[HomeResult], res: ProgramResult, *, method: str,
                  settings: dict | None = None, price_per_kwh: float | None = None) -> str:
    s = load_defaults() | (settings or {})
    if method == "billing":
        how = ("billing-period baseline (utility bills, plus meter data aggregated to calendar months where no bill "
               "covers them), use per day regressed on period-average heating and cooling degree-days")
        cv_max = s["billing_cvrmse_max"]
    else:
        how = f"daily baseline regressed on outdoor temperature ({'OpenEEmeter CalTRACK' if method == 'caltrack' else 'degree-day OLS'})"
        cv_max = s["cvrmse_max"]
    lines = [f"# Measurement and verification: {program}", "",
             (f"**Method:** {how}, "
             f"{s['baseline_days']} days before installation, projected onto {s['reporting_days']} days after it "
             "(IPMVP Option C, whole-building meter). Fit statistics and fractional savings uncertainty follow ASHRAE Guideline 14. "
             f"Thresholds used: CV(RMSE) ≤ {cv_max:.0%}, |NMBE| ≤ {s['nmbe_max']:.1%}, "
             f"FSU ≤ {s['fsu_max']:.0%} at {s['fsu_confidence']:.0%} confidence."), "",
             "## Result", "",
             f"- **Treated homes:** {res.n_treat}" + (f"; **comparison homes:** {res.n_comp}" if res.n_comp else "; no comparison group"),
             f"- **Median saving per home:** {_f(res.median_pct)}% (range {_f(res.min_pct)}% to {_f(res.max_pct)}%)",
             f"- **Mean saving:** {_f(res.mean_pct)}% (95% CI {_f(res.ci95[0])}% to {_f(res.ci95[1])}%, p = {_f(res.p_value, '{:.3f}')})"]
    if res.did_pct is not None:
        ci = res.did_ci95 or (None, None)
        lines.append(f"- **Against the comparison group:** {_f(res.did_pct)}% (95% CI {_f(ci[0])}% to {_f(ci[1])}%)")
    lines.append(f"- **By season (treated, mean):** winter {_f(res.winter_pct)}%, summer {_f(res.summer_pct)}%")
    tot = f"- **Total metered savings:** {res.total_savings_kwh:,.0f} kWh over the reporting period"
    if price_per_kwh:
        tot += f" (about ${res.total_savings_kwh * price_per_kwh:,.0f} at ${price_per_kwh:.3f}/kWh)"
    lines += [tot, ""]
    if res.excluded:
        lines += [f"**Excluded:** {', '.join(res.excluded)}.", ""]
    if res.flags:
        lines += ["## Flags", ""] + [f"- {f}" for f in res.flags] + [""]
    lines += ["## Per home", "", "| Home | Arm | Saving | Winter | Summer | CV(RMSE) | NMBE | FSU | Fit | Notes |",
              "|---|---|---:|---:|---:|---:|---:|---:|---|---|"]
    for h in homes:
        lines.append(f"| {h.home_id} | {h.arm} | {_f(h.savings_pct)}% | {_f(h.winter_savings_pct)}% | {_f(h.summer_savings_pct)}% "
                     f"| {h.cvrmse:.1%} | {h.nmbe:.2%} | {_f(h.fsu * 100 if math.isfinite(h.fsu) else None, '{:.0f}')}% "
                     f"| {'pass' if h.passes_fit and h.passes_fsu else 'check'} | {'; '.join(h.flags)} |")
    lines += ["", "*All savings are labelled measured (metered, weather-normalized). Household data is not published.*", ""]
    return "\n".join(lines)
