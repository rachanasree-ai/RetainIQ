"""Score customers with a saved model."""

from dataclasses import dataclass

import pandas as pd

from app.core.config import Settings
from app.ml import schema
from app.ml.explain import ChurnExplainer
from app.ml.registry import SavedModel, load_model
from app.ml.risk import categorize


@dataclass(frozen=True)
class Factor:
    feature: str
    value: str
    contribution: float

    @property
    def direction(self) -> str:
        return "increases" if self.contribution > 0 else "decreases"


class ChurnPredictor:
    """Handles one customer or many: a single customer is a frame with one row."""

    def __init__(self, saved: SavedModel, settings: Settings):
        self.version: str = saved.metadata["version"]
        self.threshold: float = saved.metadata["threshold"]
        self._model = saved.model
        self._settings = settings
        self._explainer = ChurnExplainer(saved.model, saved.background)

    @classmethod
    def load(cls, settings: Settings, version: str | None = None) -> "ChurnPredictor":
        return cls(load_model(settings.models_dir, version), settings)

    def predict(
        self,
        customers: pd.DataFrame,
        *,
        medium_from: float | None = None,
        high_from: float | None = None,
    ) -> pd.DataFrame:
        """Without risk limits, the ones from the settings apply."""
        probability = self._model.predict_proba(customers)[:, 1]
        category = categorize(
            probability,
            medium_from=medium_from or self._settings.risk_medium_from,
            high_from=high_from or self._settings.risk_high_from,
        )
        return pd.DataFrame(
            {
                schema.ID: customers[schema.ID].to_numpy(),
                "churn_probability": probability,
                "risk_category": category.to_numpy(),
                "contact_recommended": probability >= self.threshold,
                "model_version": self.version,
            }
        )

    def contributions(self, customers: pd.DataFrame) -> pd.DataFrame:
        """How far each feature moved each customer's score, in the order given."""
        values, _ = self._explainer.contributions(customers.reset_index(drop=True))
        return values

    def explain(self, customers: pd.DataFrame, top: int = 3) -> list[list[Factor]]:
        """The features that moved each customer's score most, in either direction."""
        customers = customers.reset_index(drop=True)
        contributions = self.contributions(customers)
        explanations = []
        for label, row in contributions.iterrows():
            strongest = row[row != 0].abs().nlargest(top).index
            explanations.append(
                [
                    Factor(name, str(customers.loc[label, name]), float(row[name]))
                    for name in strongest
                ]
            )
        return explanations
