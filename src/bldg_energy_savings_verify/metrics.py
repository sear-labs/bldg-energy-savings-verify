"""Baseline fit statistics and savings uncertainty (ASHRAE Guideline 14 style).

These are computed here, from residuals, rather than taken from whichever
modelling library fitted the baseline, so the same definitions apply to every
model and the report can say exactly what was computed.
"""
from __future__ import annotations

from math import sqrt

import numpy as np
from scipy import stats


def cvrmse(observed, predicted, n_params: int) -> float:
    """Coefficient of variation of the RMSE, with the parameter count in the denominator."""
    o, p = np.asarray(observed, float), np.asarray(predicted, float)
    n = len(o)
    if n <= n_params:
        raise ValueError("need more observations than parameters")
    return float(sqrt(np.sum((o - p) ** 2) / (n - n_params)) / np.mean(o))


def nmbe(observed, predicted, n_params: int) -> float:
    """Normalized mean bias error: positive means the model under-predicts on average."""
    o, p = np.asarray(observed, float), np.asarray(predicted, float)
    n = len(o)
    if n <= n_params:
        raise ValueError("need more observations than parameters")
    return float(np.sum(o - p) / ((n - n_params) * np.mean(o)))


def lag1_autocorrelation(residuals) -> float:
    """Lag-1 autocorrelation of the baseline residuals (in time order)."""
    r = np.asarray(residuals, float)
    r = r - r.mean()
    den = np.sum(r * r)
    return float(np.sum(r[1:] * r[:-1]) / den) if den > 0 else 0.0


def effective_n(n: int, rho: float) -> float:
    """Effective number of independent points, n' = n (1 - rho) / (1 + rho), floored at 2."""
    rho = min(max(rho, -0.99), 0.99)
    return max(n * (1 - rho) / (1 + rho), 2.0)


def fractional_savings_uncertainty(cv: float, savings_fraction: float, n_baseline: int, m_reporting: int,
                                   rho: float, *, confidence: float = 0.68, coefficient: float = 1.26) -> float:
    """Guideline 14 fractional savings uncertainty: the half-width of the savings interval as a share of savings.

    ``cv`` is the baseline CV(RMSE) (a fraction), ``savings_fraction`` the savings as a share of the
    predicted reporting-period use. Returns inf when savings are zero.
    """
    if savings_fraction == 0:
        return float("inf")
    n_eff = effective_n(n_baseline, rho)
    t = stats.t.ppf(0.5 + confidence / 2, max(n_eff - 1, 1))
    return float(coefficient * t * cv * sqrt((n_baseline / n_eff) * (1 + 2 / n_baseline) * (1 / m_reporting))
                 / abs(savings_fraction))
