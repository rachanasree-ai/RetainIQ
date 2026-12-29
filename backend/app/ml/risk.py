"""Turn a churn probability into a risk category."""

from enum import StrEnum

import numpy as np
import pandas as pd


class RiskCategory(StrEnum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"


def categorize(probability: np.ndarray, *, medium_from: float, high_from: float) -> pd.Series:
    """Each limit belongs to the higher category: exactly 0.70 is High."""
    values = np.asarray(probability, dtype=float)
    if np.isnan(values).any() or (values < 0).any() or (values > 1).any():
        raise ValueError("Probabilities must be between 0 and 1")
    categories = pd.cut(
        values,
        bins=[0, medium_from, high_from, np.inf],
        labels=[category.value for category in RiskCategory],
        right=False,
    )
    return pd.Series(categories)
