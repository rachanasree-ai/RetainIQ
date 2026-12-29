"""Group customers by how long they have stayed and how much they pay, using K-Means.

Only two features are used, because groups must be easy to describe. Churn risk is not one of
them: it is reported per group afterwards. Gender and age are never used.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler

FEATURES = ["tenure_months", "monthly_charges"]
MIN_CUSTOMERS = 100
GROUP_COUNTS = range(3, 7)
RESAMPLES = 10
SAMPLE_SHARE = 0.8
MIN_STABILITY = 0.8
NEWER_UP_TO_MONTHS = 24


class SegmentationError(Exception):
    """No useful groups can be made. The message says why."""


@dataclass(frozen=True)
class Grouping:
    labels: np.ndarray
    names: list[str]
    separation: float  # silhouette: 1 is perfectly separate, 0 is overlapping
    stability: float  # agreement when the groups are made again from part of the customers


def find_groups(customers: pd.DataFrame, seed: int) -> Grouping:
    """Try several numbers of groups. Keep the best separated one that is also stable."""
    if len(customers) < MIN_CUSTOMERS:
        raise SegmentationError(f"Segments need at least {MIN_CUSTOMERS} active customers")
    known = customers[FEATURES].astype(float)
    known = known.fillna(known.median())
    values = StandardScaler().fit_transform(known)
    if len(np.unique(values, axis=0)) <= max(GROUP_COUNTS):
        raise SegmentationError("The customers are too similar to form segments")

    options = []
    for count in GROUP_COUNTS:
        labels = _kmeans(count, seed).fit_predict(values)
        stability = _stability(values, labels, count, seed)
        if stability >= MIN_STABILITY:
            options.append((silhouette_score(values, labels), stability, labels))
    if not options:
        raise SegmentationError("No stable segments were found in this data")
    separation, stability, labels = max(options, key=lambda option: option[0])
    return Grouping(labels, _names(known, labels), float(separation), stability)


def _kmeans(count: int, seed: int) -> KMeans:
    return KMeans(count, n_init=10, random_state=seed)


def _stability(values: np.ndarray, labels: np.ndarray, count: int, seed: int) -> float:
    """1 means that every resample leads to the same groups."""
    random = np.random.default_rng(seed)
    size = int(SAMPLE_SHARE * len(values))
    scores = []
    for number in range(RESAMPLES):
        sample = random.choice(len(values), size, replace=False)
        again = _kmeans(count, number).fit(values[sample]).predict(values)
        scores.append(adjusted_rand_score(labels, again))
    return float(np.mean(scores))


def _names(known: pd.DataFrame, labels: np.ndarray) -> list[str]:
    """Describe each group by its averages. Groups that sound the same also get the amount."""
    centers = known.groupby(labels).mean()
    middle = known["monthly_charges"].median()
    names = [
        f"{'Newer' if row.tenure_months <= NEWER_UP_TO_MONTHS else 'Long-standing'} customers, "
        f"{'larger' if row.monthly_charges > middle else 'smaller'} bills"
        for row in centers.itertuples()
    ]
    return [
        name
        if names.count(name) == 1
        else f"{name} (about {row.tenure_months:.0f} months, ${row.monthly_charges:.0f})"
        for name, row in zip(names, centers.itertuples(), strict=True)
    ]
