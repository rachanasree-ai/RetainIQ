"""Separate training customers from held-out test customers."""

import pandas as pd
from sklearn.model_selection import train_test_split

from app.ml import schema


def split_train_test(
    frame: pd.DataFrame, *, test_size: float, seed: int
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split so that both parts keep the same churn rate (stratified) and are reproducible."""
    train, test = train_test_split(
        frame, test_size=test_size, random_state=seed, stratify=frame[schema.TARGET]
    )
    return train.reset_index(drop=True), test.reset_index(drop=True)
