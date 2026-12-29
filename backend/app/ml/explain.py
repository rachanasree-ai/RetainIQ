"""Explain predictions with SHAP: how much each feature moved a customer's score.

A contribution describes how the model used a feature. It does not prove that the feature
causes customers to leave.
"""

import numpy as np
import pandas as pd
import shap
from sklearn.base import BaseEstimator
from sklearn.calibration import CalibratedClassifierCV
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from app.ml.features import MODEL_FEATURES, SOURCE_FEATURE

BACKGROUND_SIZE = 200


def underlying_pipeline(model: BaseEstimator) -> Pipeline:
    """Calibration keeps the order of customers, so the model beneath it is what we explain."""
    if isinstance(model, CalibratedClassifierCV):
        return model.calibrated_classifiers_[0].estimator
    return model


def sample_background(model: BaseEstimator, inputs: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Typical customers, already encoded. Contributions are measured against their average."""
    size = min(BACKGROUND_SIZE, len(inputs))
    rows = inputs.sample(size, random_state=seed)
    return underlying_pipeline(model)["prepare"].transform(rows).reset_index(drop=True)


class ChurnExplainer:
    def __init__(self, model: BaseEstimator, background: pd.DataFrame):
        pipeline = underlying_pipeline(model)
        self._prepare = pipeline["prepare"]
        estimator = pipeline["model"]
        if isinstance(estimator, LogisticRegression):
            masker = shap.maskers.Independent(background, max_samples=len(background))
            self._explainer = shap.LinearExplainer(estimator, masker)
        else:
            self._explainer = shap.TreeExplainer(estimator)

    def contributions(self, inputs: pd.DataFrame) -> tuple[pd.DataFrame, float]:
        """Return one row per customer and one column per feature, plus the starting value."""
        encoded = self._prepare.transform(inputs)
        result = self._explainer(encoded)
        values, base = np.asarray(result.values), np.asarray(result.base_values)
        if values.ndim == 3:  # some tree models report "stays" and "leaves" separately
            values, base = values[:, :, 1], base[:, 1]
        # Add up "contract_One year", "contract_Two year"... into one number for contract.
        per_column = pd.DataFrame(values, columns=encoded.columns, index=inputs.index)
        per_feature = per_column.T.groupby(SOURCE_FEATURE).sum().T[MODEL_FEATURES]
        return per_feature, float(np.ravel(base)[0])


def global_importance(contributions: pd.DataFrame) -> pd.Series:
    """Average size of each feature's contribution, ignoring its direction."""
    return contributions.abs().mean().sort_values(ascending=False).rename("importance")
