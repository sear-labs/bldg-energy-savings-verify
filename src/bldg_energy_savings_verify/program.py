"""Program-level results: across homes, and against a comparison group.

The baseline-only result (treated homes' own predicted-vs-metered savings) is
reported beside the comparison-group result (difference in differences: treated
homes' savings minus comparison homes' "savings" over the same months). A
baseline can pass every fit test and still be wrong if something changed for
everyone at once (a rate change, a heat wave the model never saw, a pandemic).
The comparison group catches that; the baseline-only figure cannot.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import stats

from .quality import weakest
from .savings import HomeResult, load_defaults


@dataclass
class ProgramResult:
    n_treat: int
    n_comp: int
    mean_pct: float
    median_pct: float
    min_pct: float
    max_pct: float
    ci95: tuple
    p_value: float
    did_pct: float | None
    did_ci95: tuple | None
    did_p_value: float | None
    total_savings_kwh: float
    winter_pct: float
    summer_pct: float
    excluded: list
    flags: list
    unit: str = "kWh"          # unit of total_savings_kwh (the name predates gas support)
    quality: str = "unlabelled"   # the weakest of the homes' data-quality labels


def _ci(x: np.ndarray) -> tuple[tuple, float]:
    if len(x) < 2:
        return (float("nan"), float("nan")), float("nan")
    m, se = x.mean(), x.std(ddof=1) / np.sqrt(len(x))
    h = stats.t.ppf(0.975, len(x) - 1) * se
    p = 2 * stats.t.sf(abs(m / se), len(x) - 1) if se > 0 else 0.0
    return (float(m - h), float(m + h)), float(p)


def program_savings(results: list[HomeResult], *, exclude=(), settings: dict | None = None) -> ProgramResult:
    """Combine per-home results. ``exclude`` lists home ids left out (vacancies etc.); they are reported."""
    s = load_defaults() | (settings or {})
    kept = [r for r in results if r.home_id not in set(exclude)]
    t = [r for r in kept if r.arm == "treatment"]
    c = [r for r in kept if r.arm == "comparison"]
    if not t:
        raise ValueError("no treated homes")
    units = {r.unit for r in kept}
    if len(units) > 1:
        raise ValueError(f"homes are in different units {sorted(units)}; combine one fuel at a time, or use total energy")
    tp = np.array([r.savings_pct for r in t])
    ci, p = _ci(tp)
    flags = []
    did = did_ci = did_p = None
    if c:
        cp = np.array([r.savings_pct for r in c])
        did = float(tp.mean() - cp.mean())
        if len(tp) > 1 and len(cp) > 1:
            welch = stats.ttest_ind(tp, cp, equal_var=False)
            se = np.sqrt(tp.var(ddof=1) / len(tp) + cp.var(ddof=1) / len(cp))
            dfw = se ** 4 / ((tp.var(ddof=1) / len(tp)) ** 2 / (len(tp) - 1) + (cp.var(ddof=1) / len(cp)) ** 2 / (len(cp) - 1))
            h = stats.t.ppf(0.975, dfw) * se
            did_ci, did_p = (did - h, did + h), float(welch.pvalue)
        if abs(did - tp.mean()) > s["did_disagreement_pct"]:
            flags.append(f"comparison homes changed by {cp.mean():+.1f}% without a retrofit: the baseline-only "
                         f"result ({tp.mean():.1f}%) and the comparison-group result ({did:.1f}%) disagree; "
                         "suspect a non-routine event and report the comparison-group result")
    if p > 0.05:
        flags.append(f"treated homes' mean saving is not distinguishable from zero (p = {p:.2f}, n = {len(t)})")
    weak = [r for r in kept if r.quality in ("estimated", "simulated")]
    if weak:
        top = max(r.estimated_share + r.simulated_share for r in weak)
        flags.append(f"{len(weak)} of {len(kept)} homes rest partly on estimated or simulated readings "
                     f"(up to {top:.0%} of a home's use); their savings are labelled estimated or simulated, not measured")
    unl = [r.home_id for r in kept if r.quality == "unlabelled"]
    if unl:
        flags.append(f"no data-quality labels for {len(unl)} of {len(kept)} homes; their savings cannot be called measured")
    w = [r.winter_savings_pct for r in t if np.isfinite(r.winter_savings_pct)]
    su = [r.summer_savings_pct for r in t if np.isfinite(r.summer_savings_pct)]
    return ProgramResult(
        n_treat=len(t), n_comp=len(c), mean_pct=float(tp.mean()), median_pct=float(np.median(tp)),
        min_pct=float(tp.min()), max_pct=float(tp.max()), ci95=ci, p_value=p,
        did_pct=did, did_ci95=did_ci, did_p_value=did_p,
        total_savings_kwh=float(sum(r.savings_kwh for r in t)),
        winter_pct=float(np.mean(w)) if w else float("nan"), summer_pct=float(np.mean(su)) if su else float("nan"),
        excluded=sorted(set(exclude) & {r.home_id for r in results}), flags=flags, unit=units.pop(),
        quality=weakest(r.quality for r in kept))
