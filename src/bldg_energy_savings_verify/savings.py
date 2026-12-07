"""Savings for one home: fit the baseline year, project it onto the reporting year, compare with the meter."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from importlib import resources

import pandas as pd

from .baseline import fit_baseline
from .metrics import cvrmse, fractional_savings_uncertainty, lag1_autocorrelation, nmbe
from .quality import data_quality


def load_defaults() -> dict:
    raw = json.loads(resources.files("bldg_energy_savings_verify").joinpath("data/defaults.json").read_text(encoding="utf-8"))
    return {k: v for k, v in raw.items() if not k.startswith("_")}


@dataclass
class HomeResult:
    """One home's result. ``predicted_kwh``, ``observed_kwh`` and ``savings_kwh`` are in ``unit``
    (kWh for electricity; ccf or therm for gas; kWh-eq for total energy): the names predate gas support."""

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
    unit: str = "kWh"
    season_totals: dict = field(default_factory=dict)   # {"winter": [predicted, observed], "summer": [...]}
    quality: str = "unlabelled"                          # measured, estimated, simulated or unlabelled (see quality.py)
    estimated_share: float = float("nan")                # share of baseline + reporting use from estimated readings
    simulated_share: float = float("nan")

    def as_dict(self) -> dict:
        return asdict(self)


def _pct(pred: pd.Series, obs: pd.Series) -> float:
    p = float(pred.sum())
    return 100 * (p - float(obs.sum())) / p if p else float("nan")


DEFAULT_UNIT = {"electricity": "kWh", "gas": "ccf"}


def home_savings(daily: pd.DataFrame, install_start, install_end, *, home_id: str = "home", arm: str = "treatment",
                 method: str = "caltrack", settings: dict | None = None, fuel: str = "electricity",
                 unit: str | None = None) -> HomeResult:
    """Savings for one home from daily data.

    ``daily`` is indexed by local date with ``observed`` (energy per day, in ``unit``) and ``temperature``
    (F). ``fuel`` is ``electricity`` or ``gas``; ``unit`` defaults to kWh or ccf. The baseline is
    the ``baseline_days`` before ``install_start``; the reporting period the ``reporting_days`` after
    ``install_end``. Days during installation are excluded. For a comparison home, pass the program's
    install dates: its "savings" then measure what changed without a retrofit.
    """
    s = load_defaults() | (settings or {})
    if fuel not in DEFAULT_UNIT:
        raise ValueError(f"fuel must be one of {tuple(DEFAULT_UNIT)}, got {fuel!r}")
    unit = unit or daily.attrs.get("unit") or DEFAULT_UNIT[fuel]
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
    quality, est_share, sim_share = data_quality([base, rep], "observed", s["estimated_share_max"])

    model = fit_baseline(base, method=method, is_electricity=fuel == "electricity",
                         **({"balance_points": s["balance_points_f"]} if method == "degree_day" else {}))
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
                      fsu=fsu, passes_fit=passes_fit, passes_fsu=fsu <= s["fsu_max"], flags=flags, unit=unit,
                      season_totals={"winter": [float(pred[w].sum()), float(obs[w].sum())],
                                     "summer": [float(pred[su].sum()), float(obs[su].sum())]},
                      quality=quality, estimated_share=est_share, simulated_share=sim_share)
