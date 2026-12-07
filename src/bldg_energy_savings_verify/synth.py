"""Known-truth test homes: simulated meters with savings planted, so the engine can be graded.

A measurement engine is trusted on real homes only if it recovers the truth on
homes where the truth is known. Each simulated home has a temperature response,
day-to-day noise with lag-1 autocorrelation, an optional planted saving after
its install date, and an optional non-routine event (NRE) that shifts every
home's use at once, treated or not.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def dallas_weather(start="2023-01-01", end="2025-12-31", seed=0) -> pd.Series:
    """A plausible North Texas daily mean temperature series (F). Synthetic, not observed."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start, end, freq="D")
    doy = idx.dayofyear.to_numpy()
    t = 66 + 19 * np.sin(2 * np.pi * (doy - 110) / 365.25)
    noise = np.zeros(len(idx))
    for i in range(1, len(idx)):  # weather persists from day to day
        noise[i] = 0.7 * noise[i - 1] + rng.normal(0, 4)
    return pd.Series(t + noise, index=idx, name="temperature")


def simulate_home(temperature: pd.Series, install_start, install_end, *, saving=0.12, base_kwh=14.0,
                  cooling_slope=0.9, heating_slope=0.7, tc=70.0, th=55.0, noise_cv=0.10, rho=0.5,
                  nre_date=None, nre_shift=0.0, seed=0) -> pd.DataFrame:
    """Daily ``observed`` kWh and ``temperature`` for one home, labelled simulated (``simulated`` column).

    ``saving`` is the true fractional reduction after ``install_end`` (0 for a comparison home).
    ``nre_shift`` is a fractional change in use from ``nre_date`` on, applied regardless of treatment.
    """
    rng = np.random.default_rng(seed)
    t = temperature.to_numpy(float)
    load = base_kwh + cooling_slope * np.maximum(t - tc, 0) + heating_slope * np.maximum(th - t, 0)
    e = np.zeros(len(t))
    sd = noise_cv * load.mean() * np.sqrt(1 - rho ** 2)
    for i in range(1, len(t)):
        e[i] = rho * e[i - 1] + rng.normal(0, sd)
    obs = load + e
    idx = temperature.index
    after = idx > pd.Timestamp(install_end)
    obs = np.where(after, obs * (1 - saving), obs)
    if nre_date is not None:
        obs = np.where(idx >= pd.Timestamp(nre_date), obs * (1 + nre_shift), obs)
    df = pd.DataFrame({"observed": obs, "temperature": t}, index=idx)
    during = (idx >= pd.Timestamp(install_start)) & (idx <= pd.Timestamp(install_end))
    df.loc[during, "observed"] = np.nan
    df["estimated"] = 0.0
    df["simulated"] = df["observed"]          # every value here comes from a model: label it so
    return df


def simulate_fleet(n_treat=20, n_comp=20, *, saving=0.12, saving_sd=0.0, install_start="2024-09-01",
                   install_end="2024-09-30", nre_date=None, nre_shift=0.0, seed=0):
    """A treated and a comparison group sharing one weather series. Returns (weather, {home_id: (arm, df)}, truth)."""
    rng = np.random.default_rng(seed)
    w = dallas_weather(seed=seed)
    homes, truth = {}, {}
    for i in range(n_treat + n_comp):
        arm = "treatment" if i < n_treat else "comparison"
        true_saving = max(rng.normal(saving, saving_sd), -0.5) if arm == "treatment" else 0.0
        hid = f"{'T' if arm == 'treatment' else 'C'}{i:03d}"
        homes[hid] = (arm, simulate_home(
            w, install_start, install_end, saving=true_saving, base_kwh=rng.uniform(9, 20),
            cooling_slope=rng.uniform(0.5, 1.3), heating_slope=rng.uniform(0.2, 1.1),
            nre_date=nre_date, nre_shift=nre_shift, seed=seed * 1000 + i))
        truth[hid] = true_saving
    return w, homes, truth
