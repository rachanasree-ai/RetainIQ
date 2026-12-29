"""The retention assistant: rules choose the advice, and a person approves it."""

import re
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models import AuditLog, CustomerPrediction
from app.services import advisor

URL = "/api/v1/recommendations"


def prediction(inputs: dict, effects: dict, *, contact: bool = True) -> CustomerPrediction:
    return CustomerPrediction(
        churn_probability=0.5,
        risk_category="Medium",
        contact_recommended=contact,
        monthly_charges_at_scoring=Decimal("80.00"),
        input_features=inputs,
        contributions=effects,
    )


@pytest.fixture
def advised(manager, active_model, new_customer):
    """A scored customer with a recommendation that waits for a decision."""
    customer = manager.post("/api/v1/customers", json=new_customer()).json()["id"]
    manager.post(f"/api/v1/customers/{customer}/predictions")
    response = manager.post(f"/api/v1/customers/{customer}/recommendations")
    assert response.status_code == 201, response.text
    return response.json()


def test_actions_follow_the_strongest_reasons():
    inputs = {
        "contract": "Month-to-month",
        "internet_service": "DSL",
        "tech_support": "No",
        "payment_method": "Electronic check",
        "tenure_months": 40,
    }
    effects = {"payment_method": 0.2, "contract": 0.9, "tech_support": 0.4, "tenure_months": -1}
    draft = advisor.draft(prediction(inputs, effects))
    codes = [action.code for action in draft.actions]
    assert codes == ["longer_contract", "tech_support", "automatic_payment"]
    assert "Expected monthly loss $40.00" in draft.summary


def test_nothing_is_offered_that_does_not_fit():
    no_internet = {"internet_service": "No", "tech_support": "No", "online_security": "No"}
    effects = {"tech_support": 0.5, "online_security": 0.5}
    draft = advisor.draft(prediction(no_internet, effects))
    assert [action.code for action in draft.actions] == ["check_in"]
    lowers = {"contract": "Month-to-month"}
    assert advisor.draft(prediction(lowers, {"contract": -0.5})).actions[0].code == "check_in"


def test_low_risk_only_gets_a_check_in():
    inputs = {"contract": "Month-to-month"}
    draft = advisor.draft(prediction(inputs, {"contract": 1}, contact=False))
    assert [action.code for action in draft.actions] == ["check_in"]
    assert "does not advise contact" in draft.summary


@pytest.mark.parametrize("rule", [*advisor.RULES, advisor.CHECK_IN])
def test_messages_never_promise_a_price_or_mention_the_prediction(rule):
    forbidden = r"[$€£₹%\[\]]|https?:|\b(discount|free|refund|churn|risk|predict\w*|cancel\w*)\b"
    assert not re.search(forbidden, rule.sentence, re.IGNORECASE)


def test_a_person_can_approve_with_corrections(manager, session, advised):
    assert advised["status"] == "pending"
    body = {"decision": "approve", "message": "Hello, we would like to talk to you soon."}
    decided = manager.post(f"{URL}/{advised['id']}/decision", json=body).json()
    assert decided["status"] == "approved"
    assert decided["edited"] is True
    assert decided["message"] == body["message"]
    assert decided["reviewed_by"] == "Test Person"
    entry = session.scalar(select(AuditLog).where(AuditLog.action == "approve"))
    assert entry.changes == {"edited": "message"}


def test_a_decision_is_final(manager, advised):
    url = f"{URL}/{advised['id']}/decision"
    rejected = manager.post(url, json={"decision": "reject", "note": "Already called"}).json()
    assert rejected["status"] == "rejected"
    assert rejected["review_note"] == "Already called"
    assert manager.post(url, json={"decision": "approve"}).status_code == 409


def test_an_analyst_cannot_approve(analyst, advised):
    url = f"{URL}/{advised['id']}/decision"
    assert analyst.post(url, json={"decision": "approve"}).status_code == 403


def test_a_new_recommendation_replaces_the_undecided_one(manager, advised):
    customer = advised["customer_id"]
    manager.post(f"/api/v1/customers/{customer}/recommendations")
    found = manager.get(URL, params={"customer_id": customer}).json()["items"]
    assert sorted(item["status"] for item in found) == ["pending", "replaced"]
    assert manager.get(URL, params={"status": "pending"}).json()["total"] == 1


def test_a_score_is_needed_first(manager, active_model, new_customer):
    customer = manager.post("/api/v1/customers", json=new_customer()).json()["id"]
    response = manager.post(f"/api/v1/customers/{customer}/recommendations")
    assert response.status_code == 409
    assert "Score this customer first" in response.text


def test_deleted_customers_disappear_from_the_list(admin, advised):
    admin.delete(f"/api/v1/customers/{advised['customer_id']}")
    assert admin.get(URL).json()["total"] == 0
    body = {"decision": "approve"}
    assert admin.post(f"{URL}/{advised['id']}/decision", json=body).status_code == 404
