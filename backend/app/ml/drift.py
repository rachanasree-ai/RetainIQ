"""Measure whether today's customers still look like the ones scored at the start.

The Population Stability Index (PSI) compares the share of customers per value. Usual reading:
below 0.1 is stable, up to 0.25 deserves a look, above that the change is large.
"""

from dataclasses import dataclass
from enum import StrEnum

import numpy as np
import pandas as pd

from app.ml.features import MODEL_CATEGORIES, TENURE

SCORE = "churn_probability"
MIN_ROWS = 100  # with fewer customers, chance alone moves the index
WATCH_FROM = 0.1
DRIFT_FROM = 0.25
SMALLEST_SHARE = 0.005  # avoids dividing by zero for a value that disappeared
MISSING = "Not known"
BINS = {
    TENURE: ([0, 7, 13, 25, 49, np.inf], ["0-6", "7-12", "13-24", "25-48", "49 or more"]),
    SCORE: ([0, 0.2, 0.4, 0.6, 0.8, np.inf], ["0-20%", "20-40%", "40-60%", "60-80%", "80-100%"]),
}


class DriftLevel(StrEnum):
    STABLE = "stable"
    WATCH = "watch"
    DRIFT = "drift"


@dataclass(frozen=True)
class FeatureDrift:
    feature: str
    psi: float
    level: DriftLevel
    before: dict[str, float]  # share of customers per value
    now: dict[str, float]


def level_of(psi: float) -> DriftLevel:
    if psi >= DRIFT_FROM:
        return DriftLevel.DRIFT
    return DriftLevel.WATCH if psi >= WATCH_FROM else DriftLevel.STABLE


def compare(before: pd.DataFrame, now: pd.DataFrame) -> list[FeatureDrift]:
    """Compare every model input and the score itself. The largest change comes first."""
    results = []
    for feature in [*MODEL_CATEGORIES, TENURE, SCORE]:
        old, new = _shares(before[feature], feature), _shares(now[feature], feature)
        values = old.index.union(new.index, sort=False)
        old, new = old.reindex(values, fill_value=0.0), new.reindex(values, fill_value=0.0)
        a, b = old.clip(lower=SMALLEST_SHARE), new.clip(lower=SMALLEST_SHARE)
        psi = float(((b - a) * np.log(b / a)).sum())
        results.append(FeatureDrift(feature, psi, level_of(psi), old.to_dict(), new.to_dict()))
    return sorted(results, key=lambda item: -item.psi)


def _shares(column: pd.Series, feature: str) -> pd.Series:
    if feature in BINS:
        edges, labels = BINS[feature]
        column = pd.cut(column.astype(float), bins=edges, labels=labels, right=False)
    return column.astype(object).fillna(MISSING).value_counts(normalize=True, sort=False)
