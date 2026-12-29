"""Scoring, history, explanations and model versions."""

import uuid

import pytest
from sqlalchemy import func, select

from app.ml.predictor import ChurnPredictor
from app.models import AuditLog, CustomerPrediction, ModelVersion
from app.services import models as model_service
from app.services.customers import CustomerService
from app.services.model_provider import ModelProvider

URL = "/api/v1/customers"


@pytest.fixture
def loaded(session, customers, active_model):
    """60 invented customers in the database. Some of them have left."""
    CustomerService(session).add_new(customers.head(60), "import")
    session.commit()
    return customers.head(60)


def test_stored_customers_score_exactly_like_the_original_data(
    analyst, loaded, api_settings, session
):
    """The trip through the database must not change what the model sees."""
    run = analyst.post("/api/v1/predictions/batch").json()
    active = loaded[loaded["churn"] == 0]
    assert run["scored"] == len(active) == sum(run["risk_counts"].values())
    assert run["newly_high_risk"] == run["risk_counts"].get("High", 0)

    expected = ChurnPredictor.load(api_settings).predict(active)
    expected = expected.set_index("customer_id")["churn_probability"]
    listed = analyst.get(URL, params={"status": "active", "page_size": 100}).json()["items"]
    actual = {c["external_id"]: c["latest_prediction"]["churn_probability"] for c in listed}
    assert actual == pytest.approx(expected.to_dict())
    assert analyst.post("/api/v1/predictions/batch").json()["newly_high_risk"] == 0


def test_history_shows_the_change_after_a_better_contract(manager, active_model, new_customer):
    customer = manager.post(URL, json=new_customer()).json()["id"]
    before = manager.post(f"{URL}/{customer}/predictions")
    assert before.status_code == 201
    assert before.json()["model_version"] == active_model.version
    plan = new_customer(plan={"contract_type": "Two year", "tenure_months": 40})["subscription"]
    manager.patch(f"{URL}/{customer}", json={"subscription": plan})
    after = manager.post(f"{URL}/{customer}/predictions").json()

    history = manager.get(f"{URL}/{customer}/predictions").json()
    assert [entry["id"] for entry in history] == [after["id"], before.json()["id"]]
    assert history[0]["change"] < 0
    assert history[1]["change"] is None
    latest = manager.get(f"{URL}/{customer}").json()["latest_prediction"]
    assert latest["id"] == after["id"]


def test_explanation_lists_factors_by_strength_and_direction(manager, active_model, new_customer):
    customer = manager.post(URL, json=new_customer()).json()["id"]
    prediction = manager.post(f"{URL}/{customer}/predictions").json()
    explanation = manager.get(f"/api/v1/predictions/{prediction['id']}/explanation").json()
    up, down = explanation["increasing"], explanation["decreasing"]
    assert all(factor["contribution"] > 0 for factor in up)
    assert all(factor["contribution"] < 0 for factor in down)
    strongest = max(up + down, key=lambda factor: abs(factor["contribution"]))
    assert prediction["top_factors"][0] == strongest
    assert {"feature": "contract", "value": "Month-to-month"}.items() <= next(
        factor for factor in up if factor["feature"] == "contract"
    ).items()
    assert "not proof" in explanation["note"]


def test_customers_with_missing_details_can_still_be_scored(analyst, active_model, make_raw):
    gaps = {"Contract": "", "Partner": "", "tenure": "", "OnlineSecurity": ""}
    raw = make_raw(gaps).to_csv(index=False).encode()
    upload = analyst.post("/api/v1/ingestion/jobs", files={"file": ("a.csv", raw)})
    assert upload.status_code == 201, upload.text
    assert analyst.post("/api/v1/predictions/batch").json()["scored"] == 1


def test_customers_who_left_or_were_deleted(analyst, active_model, new_customer):
    left = analyst.post(URL, json=new_customer("LEFT", status="churned")).json()["id"]
    assert analyst.post(f"{URL}/{left}/predictions").status_code == 409
    deleted = analyst.post(URL, json=new_customer("GONE")).json()["id"]
    prediction = analyst.post(f"{URL}/{deleted}/predictions").json()["id"]
    analyst.delete(f"{URL}/{deleted}")
    assert analyst.get(f"/api/v1/predictions/{prediction}/explanation").status_code == 404
    assert analyst.get(f"{URL}/{deleted}/predictions").status_code == 404
    assert analyst.post(f"{URL}/{uuid.uuid4()}/predictions").status_code == 404
    assert analyst.post("/api/v1/predictions/batch").json()["scored"] == 0


def test_model_versions_and_importance(analyst, manager, active_model, saved_model):
    model = analyst.get("/api/v1/models").json()[0]
    assert model["is_active"]
    algorithm = saved_model.metadata["algorithm"]
    expected = saved_model.metadata["cross_validation"]["models"][algorithm]["pr_auc"]
    assert model["metrics"]["cross_validation"]["pr_auc"] == pytest.approx(expected)
    importance = list(manager.get("/api/v1/models/active/importance").json()["importance"].values())
    assert importance == sorted(importance, reverse=True)


def test_risk_limits_match_the_settings_and_the_active_model(manager, api_settings, session):
    url = "/api/v1/settings/risk-thresholds"
    assert manager.get(url).json()["contact_from"] is None
    model = model_service.register_latest(session, api_settings)
    assert manager.get(url).json() == {
        "medium_from": api_settings.risk_medium_from,
        "high_from": api_settings.risk_high_from,
        "contact_from": pytest.approx(model.decision_threshold),
    }


def test_only_one_model_is_active(analyst, active_model, session):
    other = ModelVersion(
        version="older",
        algorithm="Model A",
        artifact_sha256="0" * 64,
        decision_threshold=0.5,
        importance={},
        trained_at=active_model.trained_at,
    )
    session.add(other)
    session.commit()
    assert analyst.post(f"/api/v1/models/{other.id}/activate").json()["is_active"]
    active = [m["version"] for m in analyst.get("/api/v1/models").json() if m["is_active"]]
    assert active == ["older"]
    # Its file does not exist, so scoring stops clearly instead of using another model.
    assert analyst.post("/api/v1/predictions/batch").status_code == 503
    assert analyst.post("/api/v1/models/999999/activate").status_code == 404


def test_registering_the_same_model_twice_adds_nothing(session, api_settings, active_model):
    again = model_service.register_latest(session, api_settings)
    assert again.id == active_model.id
    actions = select(func.count()).select_from(AuditLog).where(AuditLog.action == "activate")
    assert session.scalar(actions) == 1


def test_the_model_is_read_from_disk_once(session, api_settings, active_model, monkeypatch):
    provider = ModelProvider(api_settings)
    first = provider.active(session)[1]
    monkeypatch.setattr(ChurnPredictor, "load", None)
    assert provider.active(session)[1] is first


def test_without_a_model_nothing_is_saved(analyst, new_customer, session):
    customer = analyst.post(URL, json=new_customer()).json()["id"]
    assert analyst.post(f"{URL}/{customer}/predictions").status_code == 503
    assert session.scalar(select(func.count()).select_from(CustomerPrediction)) == 0
