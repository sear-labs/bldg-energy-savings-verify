"""Billing-period baselines: savings from monthly utility bills, alone or joined to smart-meter data.

Most homes have bills long before they have a smart meter, and a pilot often installs meters only a few
months before the work. The winter before the retrofit is then in the bills, not the meter data, and a
daily model cannot see it. This module fits the baseline on billing periods instead.

A billing table has one row per period: ``start`` (first day, inclusive), ``end`` (the next meter-read
date, exclusive) and ``use`` (energy in the period, in the fuel's unit: kWh, ccf or therm; a column
named ``kwh`` is accepted too). Periods need not be calendar months or equal in length. Smart-meter data
joins the same table through :func:`bills_from_daily` (complete calendar months) and
:func:`combine_bills` (bills first; meter months that overlap a bill are dropped).

Model (PRISM / CalTRACK billing form): use per day = a + b * mean daily CDD(tc) + c * mean daily HDD(th)
over each period, fitted by least squares weighted by period length, balance points chosen from a grid
by adjusted R-squared, negative slopes dropped. CV(RMSE) and NMBE are computed on period totals, as
ASHRAE Guideline 14 does for monthly data, against its stricter monthly threshold (``billing_cvrmse_max``).
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .metrics import cvrmse, fractional_savings_uncertainty, lag1_autocorrelation, nmbe
from .quality import QUALITY_COLS, data_quality
from .savings import HomeResult, load_defaults

COLUMNS = ("start", "end", "use")


def _norm(bills: pd.DataFrame) -> pd.DataFrame:
    if "use" not in bills and "kwh" in bills:
        bills = bills.rename(columns={"kwh": "use"})
    missing = [c for c in COLUMNS if c not in bills]
    if missing:
        raise ValueError(f"billing table needs columns {COLUMNS}; missing {missing}")
    b = bills.loc[:, list(COLUMNS) + [c for c in QUALITY_COLS if c in bills]].copy()
    b["start"] = pd.to_datetime(b["start"]).dt.normalize()
    b["end"] = pd.to_datetime(b["end"]).dt.normalize()
    b["use"] = b["use"].astype(float)
    b = b.dropna(subset=list(COLUMNS)).sort_values("start").reset_index(drop=True)
    if (b["end"] <= b["start"]).any():
        raise ValueError("every billing period must end after it starts (end is the next read date, exclusive)")
    b["days"] = (b["end"] - b["start"]).dt.days
    return b


def period_degree_days(temperature: pd.Series, starts, ends, base: float, kind: str,
                       min_coverage: float = 0.9) -> np.ndarray:
    """Mean daily cooling or heating degree-days over each period (``end`` exclusive).

    Days without a temperature are skipped; a period with less than ``min_coverage`` of its days
    covered gets NaN.
    """
    t = temperature.astype(float)
    t.index = pd.DatetimeIndex(t.index).normalize()
    dd = (t - base).clip(lower=0) if kind == "cooling" else (base - t).clip(lower=0) if kind == "heating" else None
    if dd is None:
        raise ValueError("kind must be 'cooling' or 'heating'")
    out = []
    for s, e in zip(pd.DatetimeIndex(starts), pd.DatetimeIndex(ends)):
        days = (e - s).days
        chunk = dd.loc[s: e - pd.Timedelta(days=1)].dropna()
        out.append(chunk.mean() if days > 0 and len(chunk) >= min_coverage * days else np.nan)
    return np.array(out, float)


def period_mean_temperature(temperature: pd.Series, starts, ends) -> np.ndarray:
    t = temperature.astype(float)
    t.index = pd.DatetimeIndex(t.index).normalize()
    return np.array([t.loc[s: e - pd.Timedelta(days=1)].mean() for s, e in zip(starts, ends)], float)


def bills_from_daily(daily, *, min_coverage: float = 1.0) -> pd.DataFrame:
    """Aggregate daily meter data to complete calendar months.

    ``daily`` is a DataFrame with ``observed`` (and optionally the ``estimated`` / ``simulated`` quality
    columns, which are summed alongside) or a Series of daily use.
    """
    df = daily.copy() if isinstance(daily, pd.DataFrame) else daily.rename("observed").to_frame()
    qcols = [c for c in QUALITY_COLS if c in df]
    df = df[["observed"] + qcols].astype(float)
    df.index = pd.DatetimeIndex(df.index).normalize()
    rows = []
    for m, g in df.groupby(df.index.to_period("M")):
        start = m.to_timestamp()
        end = (m + 1).to_timestamp()
        days = (end - start).days
        n = g["observed"].notna().sum()
        if n >= min_coverage * days and g.index.min() == start and g.index.max() == end - pd.Timedelta(days=1):
            row = {"start": start, "end": end, "use": float(g["observed"].sum()) * days / n}
            row |= {c: float(g[c].sum()) * days / n for c in qcols}
            rows.append(row)
    out = _norm(pd.DataFrame(rows, columns=list(COLUMNS) + qcols))
    if isinstance(daily, (pd.DataFrame, pd.Series)) and "unit" in daily.attrs:
        out.attrs["unit"] = daily.attrs["unit"]
    return out


def combine_bills(*tables: pd.DataFrame) -> pd.DataFrame:
    """Join billing tables. Earlier tables win: a later period overlapping any kept period is dropped."""
    kept: list[pd.DataFrame] = []
    for tbl in tables:
        b = _norm(tbl)
        if kept:
            k = pd.concat(kept)
            overlap = np.array([((k["start"] < e) & (k["end"] > s)).any() for s, e in zip(b["start"], b["end"])], bool)
            b = b[~overlap]
        kept.append(b)
    out = pd.concat(kept).sort_values("start").reset_index(drop=True)
    units = {t.attrs["unit"] for t in tables if "unit" in t.attrs}
    if len(units) > 1:
        raise ValueError(f"cannot combine billing tables in different units: {sorted(units)}")
    if units:
        out.attrs["unit"] = units.pop()
    return out


@dataclass
class BillingBaseline:
    tc: float
    th: float
    use_c: bool
    use_h: bool
    coef: list
    adj_r2: float
    temp_range: tuple

    @property
    def n_params(self) -> int:
        return 1 + int(self.use_c) + int(self.use_h)

    def _x(self, starts, ends, temperature):
        cols = [np.ones(len(starts))]
        if self.use_c:
            cols.append(period_degree_days(temperature, starts, ends, self.tc, "cooling"))
        if self.use_h:
            cols.append(period_degree_days(temperature, starts, ends, self.th, "heating"))
        return np.column_stack(cols)

    def predict_per_day(self, bills: pd.DataFrame, temperature: pd.Series) -> np.ndarray:
        return self._x(bills["start"], bills["end"], temperature) @ np.array(self.coef)

    def predict(self, bills: pd.DataFrame, temperature: pd.Series) -> np.ndarray:
        """Predicted use for each period, in the bills' unit."""
        return self.predict_per_day(bills, temperature) * bills["days"].to_numpy()


def fit_billing_baseline(bills: pd.DataFrame, temperature: pd.Series, balance_points=tuple(range(45, 81))) -> BillingBaseline:
    b = _norm(bills)
    y = (b["use"] / b["days"]).to_numpy()
    wts = b["days"].to_numpy(float)
    cdd = {bp: period_degree_days(temperature, b["start"], b["end"], bp, "cooling") for bp in balance_points}
    hdd = {bp: period_degree_days(temperature, b["start"], b["end"], bp, "heating") for bp in balance_points}
    ok = np.isfinite(cdd[balance_points[0]])
    if not ok.all():
        raise ValueError(f"{int((~ok).sum())} billing periods lack temperature data")
    n = len(y)
    best = None
    for tc, th in itertools.product(balance_points, balance_points):
        if th > tc:
            continue
        for use_c, use_h in ((True, True), (True, False), (False, True), (False, False)):
            cols = [np.ones(n)] + ([cdd[tc]] if use_c else []) + ([hdd[th]] if use_h else [])
            x = np.column_stack(cols)
            k = x.shape[1]
            if n - k < 2:
                continue
            sw = np.sqrt(wts)
            coef, *_ = np.linalg.lstsq(x * sw[:, None], y * sw, rcond=None)
            if np.any(coef[1:] < 0):
                continue
            ss_res = float(np.sum(wts * (y - x @ coef) ** 2))
            ybar = np.average(y, weights=wts)
            ss_tot = float(np.sum(wts * (y - ybar) ** 2)) or 1e-12
            adj = 1 - (ss_res / (n - k)) / (ss_tot / (n - 1))
            if best is None or adj > best[0] + 1e-12:
                best = (adj, tc, th, use_c, use_h, coef.tolist())
    adj, tc, th, use_c, use_h, coef = best
    tm = period_mean_temperature(temperature, b["start"], b["end"])
    return BillingBaseline(tc, th, use_c, use_h, coef, adj, (float(np.nanmin(tm)), float(np.nanmax(tm))))


def _mid(b: pd.DataFrame) -> pd.Series:
    return b["start"] + (b["end"] - b["start"]) / 2


def bill_savings(bills: pd.DataFrame, temperature: pd.Series, install_start, install_end, *, home_id: str = "home",
                 arm: str = "treatment", settings: dict | None = None, unit: str | None = None) -> HomeResult:
    """Savings for one home from billing periods (bills, meter months, or both joined with :func:`combine_bills`).

    Baseline: periods that end by ``install_start`` with their midpoint within ``baseline_days`` of it.
    Reporting: periods that start after ``install_end`` with their midpoint within ``reporting_days``.
    Periods overlapping the installation are left out. Seasons are assigned by each period's midpoint.
    For a comparison home, pass the program's install dates. ``unit`` (kWh, ccf, therm) labels the
    result; it defaults to the table's ``attrs["unit"]``, else kWh. The method is the same for any fuel.
    """
    s = load_defaults() | (settings or {})
    unit = unit or bills.attrs.get("unit") or "kWh"
    b = _norm(bills)
    ist, ien = pd.Timestamp(install_start), pd.Timestamp(install_end)
    mid = _mid(b)
    base = b[(b["end"] <= ist) & (mid >= ist - pd.Timedelta(days=s["baseline_days"]))].reset_index(drop=True)
    rep = b[(b["start"] > ien) & (mid <= ien + pd.Timedelta(days=s["reporting_days"]))].reset_index(drop=True)
    if len(base) < s["min_baseline_periods"] or len(rep) < 1:
        raise ValueError(f"{home_id}: too few billing periods to fit (baseline {len(base)}, reporting {len(rep)}; "
                         f"need at least {s['min_baseline_periods']} baseline billing periods)")
    quality, est_share, sim_share = data_quality([base, rep], "use", s["estimated_share_max"])
    flags = []
    if base["days"].sum() < s["min_baseline_days"]:
        flags.append(f"baseline has {int(base['days'].sum())} days (< {s['min_baseline_days']})")
    if rep["days"].sum() < s["min_reporting_days"]:
        flags.append(f"reporting period has {int(rep['days'].sum())} days (< {s['min_reporting_days']})")

    lo_bp, hi_bp = s["billing_balance_point_range_f"]
    model = fit_billing_baseline(base, temperature, tuple(range(int(lo_bp), int(hi_bp) + 1)))
    # Statistics on period totals, as Guideline 14 does for monthly bills. The day-weighted fit makes the
    # residual use sums to zero, so NMBE on totals is zero up to rounding.
    y = base["use"].to_numpy()
    fit = model.predict(base, temperature)
    cv, nb = cvrmse(y, fit, model.n_params), nmbe(y, fit, model.n_params)
    rho = lag1_autocorrelation(y / base["days"].to_numpy() - fit / base["days"].to_numpy())
    pred = model.predict(rep, temperature)
    obs = rep["use"].to_numpy()
    tot_p, tot_o = float(pred.sum()), float(obs.sum())
    pct = 100 * (tot_p - tot_o) / tot_p if tot_p else float("nan")
    rmonth = _mid(rep).dt.month
    w, su = rmonth.isin(s["winter_months"]).to_numpy(), rmonth.isin(s["summer_months"]).to_numpy()
    spct = lambda m: 100 * (pred[m].sum() - obs[m].sum()) / pred[m].sum() if m.any() and pred[m].sum() else float("nan")

    lo, hi = model.temp_range
    tr = period_mean_temperature(temperature, rep["start"], rep["end"])
    outside = int(((tr < lo - 2) | (tr > hi + 2)).sum())
    if outside:
        flags.append(f"{outside} reporting period(s) outside the baseline's temperature range ({lo:.0f}-{hi:.0f} F): extrapolated")
    fsu = fractional_savings_uncertainty(cv, pct / 100, len(base), len(rep), rho,
                                         confidence=s["fsu_confidence"], coefficient=s["fsu_coefficient"])
    passes_fit = cv <= s["billing_cvrmse_max"] and abs(nb) <= s["nmbe_max"]
    if not passes_fit:
        flags.append(f"baseline fit outside thresholds (CV(RMSE) {cv:.1%}, NMBE {nb:.2%})")
    return HomeResult(home_id=home_id, arm=arm, method="billing", baseline_days=int(base["days"].sum()),
                      reporting_days=int(rep["days"].sum()), cvrmse=cv, nmbe=nb, rho=rho, predicted_kwh=tot_p,
                      observed_kwh=tot_o, savings_kwh=tot_p - tot_o, savings_pct=pct,
                      winter_savings_pct=spct(w), summer_savings_pct=spct(su), fsu=fsu,
                      passes_fit=passes_fit, passes_fsu=fsu <= s["fsu_max"], flags=flags, unit=unit,
                      season_totals={"winter": [float(pred[w].sum()), float(obs[w].sum())],
                                     "summer": [float(pred[su].sum()), float(obs[su].sum())]},
                      quality=quality, estimated_share=est_share, simulated_share=sim_share)
