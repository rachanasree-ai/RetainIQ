"""Measure predictions. Works on any model: it only sees outcomes and probabilities."""

import numpy as np
import pandas as pd
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    roc_auc_score,
)

THRESHOLDS = np.round(np.arange(0.05, 0.96, 0.01), 2)


def ranking_metrics(outcome: np.ndarray, probability: np.ndarray) -> dict[str, float]:
    """Metrics that do not depend on a threshold."""
    return {
        "pr_auc": float(average_precision_score(outcome, probability)),
        "roc_auc": float(roc_auc_score(outcome, probability)),
        "brier": float(brier_score_loss(outcome, probability)),
    }


def decision_metrics(
    outcome: np.ndarray, probability: np.ndarray, threshold: float
) -> dict[str, float]:
    """Metrics of the yes/no decision "contact this customer" at one threshold."""
    left = np.asarray(outcome) == 1
    flagged = np.asarray(probability) >= threshold
    tp, fp = int((left & flagged).sum()), int((~left & flagged).sum())
    fn, tn = int((left & ~flagged).sum()), int((~left & ~flagged).sum())
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return {
        "threshold": float(threshold),
        "accuracy": (tp + tn) / len(flagged),
        "precision": precision,
        "recall": recall,
        "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "true_negatives": tn,
    }


def cost_by_threshold(
    outcome: np.ndarray, probability: np.ndarray, *, missed: float, unneeded: float
) -> pd.Series:
    """Average cost per customer at each threshold."""
    costs = {}
    for threshold in THRESHOLDS:
        result = decision_metrics(outcome, probability, threshold)
        total = missed * result["false_negatives"] + unneeded * result["false_positives"]
        costs[float(threshold)] = total / len(outcome)
    return pd.Series(costs, name="cost")


def calibration_table(outcome: np.ndarray, probability: np.ndarray, bins: int = 10) -> pd.DataFrame:
    """Compare predicted with observed churn in equally sized groups, from low to high risk."""
    frame = pd.DataFrame({"outcome": np.asarray(outcome), "probability": np.asarray(probability)})
    group = pd.qcut(frame["probability"], bins, labels=False, duplicates="drop")
    return frame.groupby(group).agg(
        customers=("outcome", "size"),
        predicted=("probability", "mean"),
        observed=("outcome", "mean"),
    )


def calibration_error(outcome: np.ndarray, probability: np.ndarray) -> float:
    """Average gap between predicted and observed churn, weighted by group size."""
    table = calibration_table(outcome, probability)
    gaps = (table["predicted"] - table["observed"]).abs()
    return float(np.average(gaps, weights=table["customers"]))


def bootstrap_intervals(
    outcome: np.ndarray,
    probability: np.ndarray,
    threshold: float,
    *,
    seed: int,
    rounds: int = 1000,
) -> dict[str, tuple[float, float]]:
    """95% intervals, found by re-measuring on many random resamples of the same customers."""
    outcome, probability = np.asarray(outcome), np.asarray(probability)
    random = np.random.default_rng(seed)
    samples = []
    for _ in range(rounds):
        rows = random.integers(0, len(outcome), len(outcome))
        if outcome[rows].min() == outcome[rows].max():
            continue  # a resample with one class only has no ROC-AUC
        chosen = outcome[rows], probability[rows]
        samples.append(ranking_metrics(*chosen) | decision_metrics(*chosen, threshold))
    low, high = pd.DataFrame(samples).quantile([0.025, 0.975]).to_numpy()
    names = samples[0].keys()
    return {
        name: (float(a), float(b))
        for name, a, b in zip(names, low, high, strict=True)
        if name in {"pr_auc", "roc_auc", "brier", "accuracy", "precision", "recall", "f1"}
    }


def metrics_by_group(
    outcome: pd.Series, probability: np.ndarray, threshold: float, group: pd.Series
) -> pd.DataFrame:
    """Recall and precision per group, to notice when a model serves one group worse."""
    rows = {}
    for value in sorted(group.unique()):
        inside = (group == value).to_numpy()
        result = decision_metrics(outcome[inside], probability[inside], threshold)
        rows[value] = {
            "customers": int(inside.sum()),
            "observed_churn": float(outcome[inside].mean()),
            "average_probability": float(probability[inside].mean()),
            "recall": result["recall"],
            "precision": result["precision"],
        }
    return pd.DataFrame.from_dict(rows, orient="index")
