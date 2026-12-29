"""Train, tune and compare models, using training customers only."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.model_selection import (
    RandomizedSearchCV,
    StratifiedKFold,
    cross_val_predict,
    cross_val_score,
)
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.tree import DecisionTreeClassifier
from xgboost import XGBClassifier

from app.ml import schema
from app.ml.evaluation import calibration_error, ranking_metrics
from app.ml.features import build_preprocessor

FOLDS = 5
SERVICES = [
    "phone_service",
    "multiple_lines",
    "internet_service",
    *(
        column.name
        for column in schema.CATEGORICAL_COLUMNS
        if column.raw_name in schema.INTERNET_ADDONS_RAW
    ),
]
# Calibrating adds a second model to maintain, so it must lower the Brier score by this much.
MINIMUM_CALIBRATION_GAIN = 0.0005


@dataclass(frozen=True)
class Candidate:
    label: str
    estimator: BaseEstimator
    options: dict[str, list]
    tries: int
    balance: dict  # parameters that give churned customers extra weight


@dataclass(frozen=True)
class TunedModel:
    label: str
    pipeline: Pipeline
    best_options: dict
    fold_scores: list[float]
    out_of_fold: np.ndarray

    @property
    def mean(self) -> float:
        return float(np.mean(self.fold_scores))

    @property
    def standard_error(self) -> float:
        return float(np.std(self.fold_scores, ddof=1) / np.sqrt(len(self.fold_scores)))


def build_candidates(seed: int, churn_rate: float) -> list[Candidate]:
    """The four models, ordered from easiest to hardest to explain."""
    weighted = {"class_weight": "balanced"}
    return [
        Candidate(
            "Logistic Regression",
            LogisticRegression(max_iter=2000),
            {"alpha": [0.1, 0.3, 1, 3, 10, 30, 100]},
            tries=7,
            balance=weighted,
        ),
        Candidate(
            "Decision Tree",
            DecisionTreeClassifier(random_state=seed),
            {"max_depth": [3, 4, 5, 6, 8, 10], "min_samples_leaf": [10, 25, 50, 100]},
            tries=24,
            balance=weighted,
        ),
        Candidate(
            "Random Forest",
            RandomForestClassifier(n_estimators=200, random_state=seed),
            {
                "max_depth": [6, 8, 10, 14, None],
                "min_samples_leaf": [2, 5, 10, 20],
                "max_features": ["sqrt", 0.3, 0.5],
            },
            tries=10,
            balance=weighted,
        ),
        Candidate(
            "XGBoost",
            XGBClassifier(random_state=seed, n_jobs=1),
            {
                "n_estimators": [100, 200, 300, 500],
                "learning_rate": [0.02, 0.05, 0.1],
                "max_depth": [2, 3, 4, 5],
                "min_child_weight": [1, 5, 10],
                "subsample": [0.7, 0.85, 1.0],
                "colsample_bytree": [0.6, 0.8, 1.0],
                "reg_lambda": [1, 5, 10],
            },
            tries=20,
            balance={"scale_pos_weight": (1 - churn_rate) / churn_rate},
        ),
    ]


def make_folds(seed: int) -> StratifiedKFold:
    """Every model is judged on the same folds, so the comparison is fair."""
    return StratifiedKFold(n_splits=FOLDS, shuffle=True, random_state=seed)


def tune(
    candidate: Candidate, inputs: pd.DataFrame, outcome: pd.Series, *, seed: int, jobs: int
) -> TunedModel:
    """Try several settings with cross-validation and keep the best by PR-AUC."""
    folds = make_folds(seed)
    search = RandomizedSearchCV(
        Pipeline([("prepare", build_preprocessor()), ("model", candidate.estimator)]),
        {f"model__{name}": values for name, values in candidate.options.items()},
        n_iter=candidate.tries,
        scoring="average_precision",
        cv=folds,
        random_state=seed,
        n_jobs=jobs,
    ).fit(inputs, outcome)
    best = search.best_index_
    return TunedModel(
        label=candidate.label,
        pipeline=search.best_estimator_,
        best_options={k.removeprefix("model__"): v for k, v in search.best_params_.items()},
        fold_scores=[
            float(search.cv_results_[f"split{fold}_test_score"][best]) for fold in range(FOLDS)
        ],
        out_of_fold=out_of_fold_probabilities(
            search.best_estimator_, inputs, outcome, seed=seed, jobs=jobs
        ),
    )


def out_of_fold_probabilities(
    model: BaseEstimator, inputs: pd.DataFrame, outcome: pd.Series, *, seed: int, jobs: int
) -> np.ndarray:
    """Score every training customer with a model that was not trained on that customer."""
    folds = make_folds(seed)
    return cross_val_predict(
        clone(model), inputs, outcome, cv=folds, method="predict_proba", n_jobs=jobs
    )[:, 1]


def compare_feature_choices(
    inputs: pd.DataFrame, outcome: pd.Series, *, seed: int, jobs: int
) -> dict[str, dict[str, float]]:
    """Measure what each feature decision costs or gains, using a plain Logistic Regression."""
    choices = {
        "Chosen features": {},
        "Tenure without the logarithm": {"log_tenure": False},
        "Also total_charges": {"extra": ("total_charges",)},
        "Also monthly_charges": {"extra": ("monthly_charges",)},
        "Also gender and senior_citizen": {"extra": ("gender", "senior_citizen")},
    }
    scores = {
        name: cross_val_score(
            make_pipeline(build_preprocessor(**options), LogisticRegression(max_iter=2000)),
            inputs,
            outcome,
            scoring="average_precision",
            cv=make_folds(seed),
            n_jobs=jobs,
        )
        for name, options in choices.items()
    }
    chosen = scores["Chosen features"]
    return {
        name: {"pr_auc": float(values.mean()), "difference": float((values - chosen).mean())}
        for name, values in scores.items()
    }


def price_explained_by_services(inputs: pd.DataFrame) -> float:
    """Share of the variation in monthly_charges that the chosen services already explain."""
    model = make_pipeline(OneHotEncoder(), LinearRegression())
    scores = cross_val_score(model, inputs[SERVICES], inputs["monthly_charges"], scoring="r2")
    return float(scores.mean())


def choose_model(models: list[TunedModel]) -> TunedModel:
    """Pick the simplest model within one standard error of the best (models are ordered)."""
    best = max(models, key=lambda model: model.mean)
    limit = best.mean - best.standard_error
    return next(model for model in models if model.mean >= limit)


def compare_class_weighting(
    chosen: TunedModel,
    candidate: Candidate,
    inputs: pd.DataFrame,
    outcome: pd.Series,
    *,
    seed: int,
    jobs: int,
) -> dict[str, dict[str, float]]:
    """Show what extra weight for churned customers does to ranking and to probabilities."""
    weighted = clone(chosen.pipeline).set_params(
        **{f"model__{name}": value for name, value in candidate.balance.items()}
    )
    probabilities = {
        "No weighting": chosen.out_of_fold,
        "Balanced weighting": out_of_fold_probabilities(
            weighted, inputs, outcome, seed=seed, jobs=jobs
        ),
    }
    return {name: _probability_quality(outcome, p) for name, p in probabilities.items()}


def choose_calibration(
    chosen: TunedModel, inputs: pd.DataFrame, outcome: pd.Series, *, seed: int, jobs: int
) -> tuple[str, BaseEstimator, np.ndarray, dict[str, dict[str, float]]]:
    """Correct the probabilities only if that clearly makes them more accurate."""
    options: dict[str, tuple[BaseEstimator, np.ndarray]] = {
        "none": (chosen.pipeline, chosen.out_of_fold)
    }
    for method in ("sigmoid", "isotonic"):
        model = CalibratedClassifierCV(
            clone(chosen.pipeline), method=method, cv=make_folds(seed), ensemble=False
        )
        options[method] = (
            model,
            out_of_fold_probabilities(model, inputs, outcome, seed=seed, jobs=jobs),
        )
    quality = {name: _probability_quality(outcome, p) for name, (_, p) in options.items()}
    winner = min(quality, key=lambda name: quality[name]["brier"])
    if quality["none"]["brier"] - quality[winner]["brier"] < MINIMUM_CALIBRATION_GAIN:
        winner = "none"
    model, probabilities = options[winner]
    if winner != "none":
        model.fit(inputs, outcome)
    return winner, model, probabilities, quality


def _probability_quality(outcome: pd.Series, probability: np.ndarray) -> dict[str, float]:
    return ranking_metrics(outcome, probability) | {
        "calibration_error": calibration_error(outcome, probability),
        "average_probability": float(probability.mean()),
    }
