"""A short measurement and verification report (Markdown). Every number is computed, none typed."""
from __future__ import annotations

import math

from .program import ProgramResult
from .savings import HomeResult, load_defaults


def _f(x, fmt="{:.1f}"):
    return "n/a" if x is None or (isinstance(x, float) and not math.isfinite(x)) else fmt.format(x)


def _data(h: HomeResult) -> str:
    if h.quality == "unlabelled":
        return "unlabelled"
    nm = h.estimated_share + h.simulated_share
    return h.quality + (f" ({nm:.0%} not measured)" if nm > 0 else "")


def _quality_note(res: ProgramResult, s: dict) -> str:
    if res.quality == "measured":
        return (f"Savings are measured: metered and weather-normalized, with no home over "
                f"{s['estimated_share_max']:.0%} of its use from estimated readings.")
    return (f"Data quality: {res.quality} (the weakest home's label; see the Data column). Savings resting on "
            "estimated, simulated or unlabelled readings are not measured savings.")


def _describe(method: str, s: dict) -> tuple[str, float]:
    if method == "billing":
        return ("billing-period baseline (utility bills, plus meter data aggregated to calendar months where no bill "
                "covers them), use per day regressed on period-average heating and cooling degree-days"), s["billing_cvrmse_max"]
    return (f"daily baseline regressed on outdoor temperature ({'OpenEEmeter CalTRACK' if method == 'caltrack' else 'degree-day OLS'})",
            s["cvrmse_max"])


def render_report(program: str, homes: list[HomeResult], res: ProgramResult, *, method: str,
                  settings: dict | None = None, price_per_kwh: float | None = None, fuel: str = "electricity",
                  gas_method: str | None = None) -> str:
    """``fuel`` is electricity, gas or total. For total, ``method`` is the electricity method and ``gas_method``
    the gas one; ``price_per_kwh`` is the price per unit of the fuel measured and is ignored for total."""
    s = load_defaults() | (settings or {})
    unit = res.unit
    if fuel == "total":
        e_how, e_cv = _describe(method, s)
        g_how, g_cv = _describe(gas_method or method, s)
        how = (f"total energy: electricity ({e_how}) and gas ({g_how}) measured separately, each on its own baseline, "
               f"then added in kWh-equivalent (gas at {s['gas_kwh_per_ccf']:.2f} kWh per ccf, 29.307 per therm)")
        cv_max = None
        cv_text = f"CV(RMSE) ≤ {e_cv:.0%} (electricity) and {g_cv:.0%} (gas), per fuel"
    elif method == "billing":
        how, cv_max = _describe(method, s)
    else:
        how, cv_max = _describe(method, s)
    if fuel == "gas":
        how = f"gas ({unit}): " + how
    if cv_max is not None:
        cv_text = f"CV(RMSE) ≤ {cv_max:.0%}"
    lines = [f"# Measurement and verification: {program}", "",
             (f"**Method:** {how}, "
             f"{s['baseline_days']} days before installation, projected onto {s['reporting_days']} days after it "
             "(IPMVP Option C, whole-building meter). Fit statistics and fractional savings uncertainty follow ASHRAE Guideline 14. "
             f"Thresholds used: {cv_text}, |NMBE| ≤ {s['nmbe_max']:.1%}, "
             f"FSU ≤ {s['fsu_max']:.0%} at {s['fsu_confidence']:.0%} confidence."), "",
             "## Result", "",
             f"- **Treated homes:** {res.n_treat}" + (f"; **comparison homes:** {res.n_comp}" if res.n_comp else "; no comparison group"),
             f"- **Median saving per home:** {_f(res.median_pct)}% (range {_f(res.min_pct)}% to {_f(res.max_pct)}%)",
             f"- **Mean saving:** {_f(res.mean_pct)}% (95% CI {_f(res.ci95[0])}% to {_f(res.ci95[1])}%, p = {_f(res.p_value, '{:.3f}')})"]
    if res.did_pct is not None:
        ci = res.did_ci95 or (None, None)
        lines.append(f"- **Against the comparison group:** {_f(res.did_pct)}% (95% CI {_f(ci[0])}% to {_f(ci[1])}%)")
    lines.append(f"- **By season (treated, mean):** winter {_f(res.winter_pct)}%, summer {_f(res.summer_pct)}%")
    tot = f"- **Total metered savings:** {res.total_savings_kwh:,.0f} {unit} over the reporting period"
    if price_per_kwh and fuel != "total":
        tot += f" (about ${res.total_savings_kwh * price_per_kwh:,.0f} at ${price_per_kwh:.3f}/{unit})"
    lines += [tot, ""]
    if res.excluded:
        lines += [f"**Excluded:** {', '.join(res.excluded)}.", ""]
    if res.flags:
        lines += ["## Flags", ""] + [f"- {f}" for f in res.flags] + [""]
    lines += ["## Per home", "", "| Home | Arm | Saving | Winter | Summer | CV(RMSE) | NMBE | FSU | Fit | Data | Notes |",
              "|---|---|---:|---:|---:|---:|---:|---:|---|---|---|"]
    for h in homes:
        lines.append(f"| {h.home_id} | {h.arm} | {_f(h.savings_pct)}% | {_f(h.winter_savings_pct)}% | {_f(h.summer_savings_pct)}% "
                     f"| {_f(h.cvrmse * 100, '{:.1f}')}% | {_f(h.nmbe * 100, '{:.2f}')}% | {_f(h.fsu * 100 if math.isfinite(h.fsu) else None, '{:.0f}')}% "
                     f"| {'pass' if h.passes_fit and h.passes_fsu else 'check'} | {_data(h)} | {'; '.join(h.flags)} |")
    lines += ["", f"*{_quality_note(res, s)} Household data is not published.*", ""]
    return "\n".join(lines)
