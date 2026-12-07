"""Data quality of a result: how much of the energy behind it was measured, estimated or simulated.

Every reading in the SEAR Lab RAID ledger carries a quality label. Daily frames and billing tables carry
that forward as two optional columns in the same unit as the energy column: ``estimated`` (use that came
from estimated readings: a utility's estimated read, a filled gap) and ``simulated`` (use from a model).
A result is labelled by the share of its baseline and reporting energy that was not measured:

* ``simulated`` if the simulated share exceeds ``estimated_share_max``;
* ``estimated`` if the estimated and simulated shares together exceed it;
* ``measured`` otherwise (the shares are still reported);
* ``unlabelled`` if the data carries no quality columns.

``estimated_share_max`` (default 5%) is a program choice: a few estimated reads in two years of interval
data do not make a whole-building measurement an estimate, but a month of estimated bills might.
"""
from __future__ import annotations

import math

import pandas as pd

LABELS = ("measured", "estimated", "unlabelled", "simulated")      # strongest to weakest
QUALITY_COLS = ("estimated", "simulated")


def data_quality(frames: list[pd.DataFrame], energy_col: str, share_max: float) -> tuple[str, float, float]:
    """(label, estimated share, simulated share) over the rows of ``frames`` (the baseline and reporting rows used)."""
    if not frames or not all(set(QUALITY_COLS) <= set(f.columns) for f in frames):
        return "unlabelled", math.nan, math.nan
    if any(f[list(QUALITY_COLS)].isna().any().any() for f in frames):
        return "unlabelled", math.nan, math.nan
    total = sum(float(f[energy_col].sum()) for f in frames)
    if total <= 0:
        return "unlabelled", math.nan, math.nan
    est = sum(float(f["estimated"].sum()) for f in frames) / total
    sim = sum(float(f["simulated"].sum()) for f in frames) / total
    label = "simulated" if sim > share_max else "estimated" if est + sim > share_max else "measured"
    return label, est, sim


def weakest(labels) -> str:
    labels = list(labels)
    return max(labels, key=LABELS.index) if labels else "unlabelled"
