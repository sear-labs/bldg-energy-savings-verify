"""Fuels and total energy.

Each fuel is measured on its own meter, in its own unit, with its own baseline: electricity in kWh,
gas in ccf or therms. Total energy adds them after measurement, converting each fuel's predicted and
metered use to kWh-equivalent. Fitting one model to a sum of fuels would mix a cooling-dominated meter
with a heating-dominated one and blur both.
"""
from __future__ import annotations

from math import hypot, isfinite

from .quality import weakest
from .savings import HomeResult, load_defaults

KWH_PER_THERM = 29.3071                  # exact: 100,000 Btu / 3,412.14 Btu per kWh
FUEL_METRICS = {
    "electricity": ("energy_kwh",),
    "gas": ("gas_ccf", "gas_therm"),
    # Off by default. Heating fuel delivered to a tank (outside Texas): one row per fill-to-full delivery.
    "other_heating": ("propane_gal", "heating_oil_gal"),
}
METRIC_UNIT = {"energy_kwh": "kWh", "gas_ccf": "ccf", "gas_therm": "therm",
               "propane_gal": "gal-propane", "heating_oil_gal": "gal-oil"}
KWH_PER_GAL = {"gal-propane": 91_452 / 3_412.14, "gal-oil": 138_500 / 3_412.14}   # EIA heat contents


def kwh_equivalent_factor(unit: str, settings: dict | None = None) -> float:
    """kWh-equivalent per unit. ccf uses ``gas_kwh_per_ccf`` (set it from the bill's heat content when known)."""
    s = load_defaults() | (settings or {})
    factors = {"kWh": 1.0, "kWh-eq": 1.0, "therm": KWH_PER_THERM, "ccf": float(s["gas_kwh_per_ccf"])} | KWH_PER_GAL
    if unit not in factors:
        raise ValueError(f"no kWh-equivalent factor for unit {unit!r}; known: {sorted(factors)}")
    return factors[unit]


def total_energy_savings(results: list[HomeResult], settings: dict | None = None) -> HomeResult:
    """Combine one home's per-fuel results into total energy (kWh-equivalent).

    Savings, seasons and totals are exact sums of the converted predictions and meter readings. The
    fractional savings uncertainty combines each fuel's absolute uncertainty in quadrature (the fuels'
    baseline errors are treated as independent). Fit statistics stay per fuel: the total has no single
    baseline, so ``cvrmse``, ``nmbe`` and ``rho`` are NaN and ``passes_fit`` requires every fuel to pass.
    A home with one fuel (all-electric) returns that fuel, converted. Data quality is the weakest of the
    fuels'; the estimated and simulated shares are the largest of the fuels' (conservative).
    """
    if not results:
        raise ValueError("no results to combine")
    hid, arm = results[0].home_id, results[0].arm
    if any(r.home_id != hid or r.arm != arm for r in results):
        raise ValueError("total energy combines results for the same home and arm only")
    units = [r.unit for r in results]
    if len(set(units)) < len(units) and len(results) > 1:
        raise ValueError(f"one result per fuel; got units {units}")
    k = [kwh_equivalent_factor(r.unit, settings) for r in results]
    pred = sum(f * r.predicted_kwh for f, r in zip(k, results))
    obs = sum(f * r.observed_kwh for f, r in zip(k, results))
    sav = pred - obs

    def season(name):
        if not all(name in r.season_totals for r in results):
            return float("nan"), [float("nan"), float("nan")]
        p = sum(f * r.season_totals[name][0] for f, r in zip(k, results))
        o = sum(f * r.season_totals[name][1] for f, r in zip(k, results))
        return (100 * (p - o) / p if p else float("nan")), [p, o]

    wpct, wtot = season("winter")
    spct, stot = season("summer")
    parts = [r.fsu * abs(r.savings_kwh) * f for f, r in zip(k, results)]
    fsu = hypot(*parts) / abs(sav) if sav and all(isfinite(p) for p in parts) else float("inf")
    s = load_defaults() | (settings or {})
    flags = [f"{r.unit}: {fl}" for r in results for fl in r.flags]
    return HomeResult(home_id=hid, arm=arm, method="total(" + "+".join(f"{r.unit}:{r.method}" for r in results) + ")",
                      baseline_days=min(r.baseline_days for r in results), reporting_days=min(r.reporting_days for r in results),
                      cvrmse=float("nan"), nmbe=float("nan"), rho=float("nan"), predicted_kwh=pred, observed_kwh=obs,
                      savings_kwh=sav, savings_pct=100 * sav / pred if pred else float("nan"),
                      winter_savings_pct=wpct, summer_savings_pct=spct, fsu=fsu,
                      passes_fit=all(r.passes_fit for r in results), passes_fsu=fsu <= s["fsu_max"], flags=flags,
                      unit="kWh-eq", season_totals={"winter": wtot, "summer": stot},
                      quality=weakest(r.quality for r in results),
                      estimated_share=max(r.estimated_share for r in results),
                      simulated_share=max(r.simulated_share for r in results))
