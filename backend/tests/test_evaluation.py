import numpy as np
import pandas as pd
import pytest

from app.ml import evaluation

OUTCOME = np.array([1, 1, 1, 0, 0, 0, 0, 0])
PROBABILITY = np.array([0.9, 0.6, 0.2, 0.7, 0.4, 0.3, 0.1, 0.05])


def test_decision_metrics_match_a_hand_calculation():
    result = evaluation.decision_metrics(OUTCOME, PROBABILITY, 0.5)
    assert (result["true_positives"], result["false_positives"]) == (2, 1)
    assert (result["false_negatives"], result["true_negatives"]) == (1, 4)
    assert result["accuracy"] == 6 / 8
    assert result["precision"] == result["recall"] == result["f1"] == pytest.approx(2 / 3)


def test_a_probability_equal_to_the_threshold_is_contacted():
    assert evaluation.decision_metrics([1, 0], np.array([0.5, 0.4]), 0.5)["true_positives"] == 1


def test_contacting_nobody_gives_zero_instead_of_an_error():
    result = evaluation.decision_metrics(OUTCOME, PROBABILITY, 0.95)
    assert result["precision"] == result["recall"] == result["f1"] == 0


def test_costs_match_a_hand_calculation():
    costs = evaluation.cost_by_threshold(OUTCOME, PROBABILITY, missed=3, unneeded=1)
    assert costs[0.5] == (3 * 1 + 1 * 1) / 8


def test_best_threshold_for_honest_probabilities_matches_theory():
    """With accurate probabilities the best threshold is unneeded / (unneeded + missed)."""
    random = np.random.default_rng(0)
    probability = random.random(100_000)
    outcome = (random.random(100_000) < probability).astype(int)
    costs = evaluation.cost_by_threshold(outcome, probability, missed=3, unneeded=1)
    assert costs.idxmin() == pytest.approx(0.25, abs=0.03)


def test_calibration_error_is_small_only_for_honest_probabilities():
    random = np.random.default_rng(0)
    probability = random.random(20_000)
    outcome = (random.random(20_000) < probability).astype(int)
    assert evaluation.calibration_error(outcome, probability) < 0.02
    assert evaluation.calibration_error(outcome, probability / 2) > 0.2


def test_bootstrap_intervals_surround_the_result_and_repeat():
    random = np.random.default_rng(0)
    probability = random.random(500)
    outcome = (random.random(500) < probability).astype(int)
    first = evaluation.bootstrap_intervals(outcome, probability, 0.5, seed=1, rounds=100)
    again = evaluation.bootstrap_intervals(outcome, probability, 0.5, seed=1, rounds=100)
    assert first == again
    low, high = first["roc_auc"]
    assert low < evaluation.ranking_metrics(outcome, probability)["roc_auc"] < high


def test_groups_are_measured_separately():
    group = pd.Series(["a", "a", "b", "b"])
    outcome = pd.Series([1, 0, 1, 0])
    table = evaluation.metrics_by_group(outcome, np.array([0.9, 0.1, 0.1, 0.9]), 0.5, group)
    assert table.loc["a", "recall"] == 1
    assert table.loc["b", "recall"] == 0
