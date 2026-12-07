"""Savings for one home: fit the baseline year, project it onto the reporting year, compare with the meter."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from importlib import resources

import pandas as pd

from .baseline import fit_baseline
from .metrics import cvrmse, fractional_savings_uncertainty, lag1_autocorrelation, nmbe


def load_defaults() -> dict:
    raw = json.loads(resources.files("bldg_energy_savings_verify").joinpath("data/defaults.json").read_text(encoding="utf-8"))
    return {k: v for k, v in raw.items() if not k.startswith("_")}


@dataclass
class HomeResult:
    home_id: str
    arm: str
    method: str
    baseline_days: int
    reporting_days: int
    cvrmse: float
    nmbe: float
    rho: float
    predicted_kwh: float
    observed_kwh: float
    savings_kwh: float
    savings_pct: float
    winter_savings_pct: float
    summer_savings_pct: float
    fsu: float
    passes_fit: bool
    passes_fsu: bool
    flags: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def _pct(pred: pd.Series, obs: pd.Series) -> float:
    p = float(pred.sum())
    return 100 * (p - float(obs.sum())) / p if p else float("nan")


def home_savings(daily: pd.DataFrame, install_start, install_end, *, home_id: str = "home", arm: str = "treatment",
                 method: str = "caltrack", settings: dict | None = None) -> HomeResult:
    """Savings for one home.

    ``daily`` is indexed by local date with ``observed`` (kWh) and ``temperature`` (F). The baseline is
    the ``baseline_days`` before ``install_start``; the reporting period the ``reporting_days`` after
    ``install_end``. Days during installation are excluded. For a comparison home, pass the program's
    install dates: its "savings" then measure what changed without a retrofit.
    """
    s = load_defaults() | (settings or {})
    install_start, install_end = pd.Timestamp(install_start), pd.Timestamp(install_end)
    daily = daily.sort_index()
    base = daily.loc[install_start - pd.Timedelta(days=s["baseline_days"]): install_start - pd.Timedelta(days=1)]
    rep = daily.loc[install_end + pd.Timedelta(days=1): install_end + pd.Timedelta(days=s["reporting_days"])]
    base = base.dropna(subset=["observed", "temperature"])
    rep = rep.dropna(subset=["observed", "temperature"])
    flags = []
    if len(base) < s["min_baseline_days"]:
        flags.append(f"baseline has {len(base)} days (< {s['min_baseline_days']})")
    if len(rep) < s["min_reporting_days"]:
        flags.append(f"reporting period has {len(rep)} days (< {s['min_reporting_days']})")
    if len(base) < 30 or len(rep) < 30:
        raise ValueError(f"{home_id}: too little data to fit (baseline {len(base)} days, reporting {len(rep)} days)")

    model = fit_baseline(base, method=method, **({"balance_points": s["balance_points_f"]} if method == "degree_day" else {}))
    fit_pred = model.predict(base)
    resid = base["observed"] - fit_pred
    cv, nb = cvrmse(base["observed"], fit_pred, model.n_params), nmbe(base["observed"], fit_pred, model.n_params)
    rho = lag1_autocorrelation(resid.to_numpy())
    pred = model.predict(rep)
    obs = rep["observed"]
    pct = _pct(pred, obs)
    w = rep.index.month.isin(s["winter_months"])
    su = rep.index.month.isin(s["summer_months"])
    fsu = fractional_savings_uncertainty(cv, pct / 100, len(base), len(rep), rho,
                                         confidence=s["fsu_confidence"], coefficient=s["fsu_coefficient"])
    passes_fit = cv <= s["cvrmse_max"] and abs(nb) <= s["nmbe_max"]
    if not passes_fit:
        flags.append(f"baseline fit outside thresholds (CV(RMSE) {cv:.1%}, NMBE {nb:.2%})")
    if method == "caltrack" and model.params.get("disqualification"):
        flags.append("OpenEEmeter disqualification: " + ", ".join(model.params["disqualification"]))
    return HomeResult(home_id=home_id, arm=arm, method=method, baseline_days=len(base), reporting_days=len(rep),
                      cvrmse=cv, nmbe=nb, rho=rho, predicted_kwh=float(pred.sum()), observed_kwh=float(obs.sum()),
                      savings_kwh=float(pred.sum() - obs.sum()), savings_pct=pct,
                      winter_savings_pct=_pct(pred[w], obs[w]) if w.any() else float("nan"),
                      summer_savings_pct=_pct(pred[su], obs[su]) if su.any() else float("nan"),
                      fsu=fsu, passes_fit=passes_fit, passes_fsu=fsu <= s["fsu_max"], flags=flags)
