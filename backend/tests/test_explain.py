import numpy as np
import pytest
from scipy.special import logit
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier
from xgboost import XGBClassifier

from app.ml.explain import ChurnExplainer, global_importance, sample_background
from app.ml.features import MODEL_FEATURES, build_preprocessor

MODELS = {
    "logistic": (LogisticRegression(), logit),
    "tree": (DecisionTreeClassifier(max_depth=4, random_state=0), None),
    "forest": (RandomForestClassifier(n_estimators=20, max_depth=4, random_state=0), None),
    "xgboost": (XGBClassifier(n_estimators=20, max_depth=3, random_state=0), logit),
}


@pytest.mark.parametrize("name", MODELS)
def test_contributions_add_up_to_the_prediction(customers, name):
    """The defining property of SHAP: starting value + contributions = the model's score."""
    estimator, to_score = MODELS[name]
    pipeline = Pipeline([("prepare", build_preprocessor()), ("model", estimator)])
    pipeline.fit(customers, customers["churn"])
    explainer = ChurnExplainer(pipeline, sample_background(pipeline, customers, seed=0))

    contributions, start = explainer.contributions(customers)

    probability = pipeline.predict_proba(customers)[:, 1]
    expected = to_score(probability) if to_score else probability
    assert list(contributions.columns) == MODEL_FEATURES
    np.testing.assert_allclose(start + contributions.sum(axis=1), expected, atol=1e-3)


def test_known_driver_matters_more_than_noise_and_points_the_right_way(customers):
    pipeline = Pipeline([("prepare", build_preprocessor()), ("model", LogisticRegression())])
    pipeline.fit(customers, customers["churn"])
    explainer = ChurnExplainer(pipeline, sample_background(pipeline, customers, seed=0))
    contributions, _ = explainer.contributions(customers)

    ranking = global_importance(contributions)
    assert ranking["contract"] > ranking["online_backup"]
    monthly = customers["contract"] == "Month-to-month"
    assert (contributions.loc[monthly, "contract"] > 0).all()


def test_calibrated_models_can_be_explained(customers):
    pipeline = Pipeline([("prepare", build_preprocessor()), ("model", LogisticRegression())])
    model = CalibratedClassifierCV(pipeline, ensemble=False).fit(customers, customers["churn"])
    explainer = ChurnExplainer(model, sample_background(model, customers, seed=0))
    assert len(explainer.contributions(customers)[0]) == len(customers)
