"""Baseline models: daily energy as a function of outdoor temperature.

Two methods, behind one interface:

* ``caltrack``: OpenEEmeter's daily CalTRACK model (the industry reference
  implementation). Used by default.
* ``degree_day``: a transparent ordinary-least-squares model,
  kWh = a + b*CDD(tc) + c*HDD(th), with the balance points chosen from a grid by
  adjusted R-squared and negative slopes dropped. It has no heavy dependencies,
  every coefficient is reportable, and it is the cross-check on the first.

Both take a daily DataFrame indexed by local date with columns ``observed``
(energy per day: kWh, or ccf for gas) and ``temperature`` (degrees F) and return predictions for any period.
"""
from __future__ import annotations

import itertools
import warnings
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

METHODS = ("caltrack", "degree_day")


@dataclass
class Baseline:
    method: str
    n_params: int
    params: dict = field(default_factory=dict)
    fitted_index: pd.DatetimeIndex | None = None
    _model: object = None
    is_electricity: bool = True

    def predict(self, df: pd.DataFrame) -> pd.Series:
        if self.method == "degree_day":
            p = self.params
            x = _design(df["temperature"].to_numpy(float), p["tc"], p["th"], p["use_c"], p["use_h"])
            return pd.Series(x @ np.array(p["coef"]), index=df.index, name="predicted")
        from eemeter.eemeter import DailyReportingData
        rd = DailyReportingData(_tz(df[["temperature"]].assign(observed=np.nan)), is_electricity_data=self.is_electricity)
        out = self._model.predict(rd, ignore_disqualification=True)
        pred = out["predicted"]
        pred.index = pred.index.tz_localize(None).normalize() if pred.index.tz is not None else pred.index
        return pred.reindex(df.index).rename("predicted")


def _tz(df: pd.DataFrame, tz: str = "America/Chicago") -> pd.DataFrame:
    d = df.copy()
    d.index = pd.DatetimeIndex(d.index)
    if d.index.tz is None:
        d.index = d.index.tz_localize(tz)
    d.index.freq = None
    return d


def _design(t: np.ndarray, tc: float, th: float, use_c: bool, use_h: bool) -> np.ndarray:
    cols = [np.ones_like(t)]
    if use_c:
        cols.append(np.maximum(t - tc, 0))
    if use_h:
        cols.append(np.maximum(th - t, 0))
    return np.column_stack(cols)


def fit_degree_day(df: pd.DataFrame, balance_points=(50, 55, 60, 65, 70, 75)) -> Baseline:
    """Grid-search balance points; keep the model with the best adjusted R-squared and non-negative slopes."""
    d = df.dropna(subset=["observed", "temperature"])
    y, t = d["observed"].to_numpy(float), d["temperature"].to_numpy(float)
    n = len(y)
    best = None
    for tc, th in itertools.product(balance_points, balance_points):
        if th > tc:
            continue
        for use_c, use_h in ((True, True), (True, False), (False, True), (False, False)):
            x = _design(t, tc, th, use_c, use_h)
            coef, *_ = np.linalg.lstsq(x, y, rcond=None)
            if np.any(coef[1:] < 0):
                continue
            k = x.shape[1]
            ss_res = float(np.sum((y - x @ coef) ** 2))
            ss_tot = float(np.sum((y - y.mean()) ** 2)) or 1e-12
            adj = 1 - (ss_res / (n - k)) / (ss_tot / (n - 1))
            if best is None or adj > best[0] + 1e-12:
                best = (adj, {"tc": tc, "th": th, "use_c": use_c, "use_h": use_h, "coef": coef.tolist()}, k)
    adj, params, k = best
    params["adj_r2"] = adj
    return Baseline("degree_day", n_params=k, params=params, fitted_index=d.index)


def fit_caltrack(df: pd.DataFrame, is_electricity: bool = True) -> Baseline:
    """OpenEEmeter daily CalTRACK model. Disqualifications are recorded, not raised, so the report can show them."""
    from eemeter.eemeter import DailyBaselineData, DailyModel
    d = _tz(df[["observed", "temperature"]])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        bd = DailyBaselineData(d, is_electricity_data=is_electricity)
        model = DailyModel().fit(bd, ignore_disqualification=True)
    n_params = max(2, len([v for v in np.ravel(_coef_values(model)) if v != 0]))
    params = {"disqualification": [w.qualified_name for w in bd.disqualification],
              "warnings": [w.qualified_name for w in bd.warnings]}
    return Baseline("caltrack", n_params=n_params, params=params, fitted_index=df.index, _model=model,
                    is_electricity=is_electricity)


def _coef_values(model) -> list:
    """Best-effort count of fitted coefficients in an eemeter daily model (for CV(RMSE) degrees of freedom)."""
    try:
        sub = model.params.submodels
        vals = []
        for m in sub.values():
            c = m.coefficients
            vals += [v for v in (c.model_dump().values() if hasattr(c, "model_dump") else []) if isinstance(v, (int, float))]
        return vals or [1, 1]
    except Exception:  # noqa: BLE001 - eemeter internals change between versions; fall back to a two-parameter count
        return [1, 1]


def fit_baseline(df: pd.DataFrame, method: str = "caltrack", *, is_electricity: bool = True, **kw) -> Baseline:
    """``is_electricity=False`` for gas (OpenEEmeter treats the two differently; the degree-day model does not)."""
    if method == "caltrack":
        return fit_caltrack(df, is_electricity)
    if method == "degree_day":
        return fit_degree_day(df, **kw)
    raise ValueError(f"method must be one of {METHODS}, got {method!r}")
