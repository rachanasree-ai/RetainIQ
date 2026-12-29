import pytest
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from app.ml import training
from app.ml.features import build_preprocessor


def tuned(label, scores, pipeline=None, out_of_fold=None):
    return training.TunedModel(label, pipeline, {}, scores, out_of_fold)


def test_simplest_model_wins_when_scores_are_close():
    models = [tuned("simple", [0.64, 0.66, 0.65]), tuned("complex", [0.63, 0.69, 0.66])]
    assert training.choose_model(models).label == "simple"


def test_complex_model_wins_when_it_is_clearly_better():
    models = [tuned("simple", [0.60, 0.61, 0.60]), tuned("complex", [0.70, 0.71, 0.70])]
    assert training.choose_model(models).label == "complex"


@pytest.mark.parametrize(
    ("weight", "expected"), [(None, {"none"}), ({1: 20}, {"sigmoid", "isotonic"})]
)
def test_calibration_is_added_only_when_probabilities_are_distorted(customers, weight, expected):
    outcome = customers["churn"]
    model = LogisticRegression(class_weight=weight, max_iter=2000)
    pipeline = Pipeline([("prepare", build_preprocessor()), ("model", model)])
    options = {"seed": 0, "jobs": 1}
    before = training.out_of_fold_probabilities(pipeline, customers, outcome, **options)
    chosen = tuned("test", [], pipeline.fit(customers, outcome), before)

    method, fitted, after, _ = training.choose_calibration(chosen, customers, outcome, **options)

    assert method in expected
    assert abs(after.mean() - outcome.mean()) < 0.03
    assert fitted.predict_proba(customers).shape == (len(customers), 2)
