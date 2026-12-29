"""Campaigns: who takes part, who may be contacted, and what is counted."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.models import RoleName

URL = "/api/v1/campaigns"
PLAN = {"name": "Spring calls", "starts_on": "2026-03-01", "ends_on": "2026-03-31"}


@pytest.fixture
def campaign(manager, scored_customers) -> str:
    """A draft campaign with the three customers of the highest expected loss."""
    created = manager.post(URL, json=PLAN)
    assert created.status_code == 201, created.text
    address = f"{URL}/{created.json()['id']}"
    assert manager.post(f"{address}/customers", json={"highest_loss": 3}).json() == {"added": 3}
    return address


def members(client, campaign) -> list[dict]:
    return client.get(f"{campaign}/customers").json()["items"]


def approve(client, member) -> None:
    url = f"/api/v1/recommendations/{member['recommendation_id']}/decision"
    assert client.post(url, json={"decision": "approve"}).status_code == 200


def contact(client, member):
    url = f"/api/v1/campaign-customers/{member['id']}"
    return client.patch(url, json={"action_status": "contacted"})


def test_the_highest_expected_loss_joins_first(manager, campaign, scored_customers):
    found = members(manager, campaign)
    top = [record.customer.external_id for record in scored_customers[:3]]
    assert [member["external_id"] for member in found] == top
    assert {member["recommendation_status"] for member in found} == {"pending"}
    waiting = manager.get("/api/v1/recommendations", params={"status": "pending"}).json()["items"]
    assert [item["external_id"] for item in waiting] == top


def test_nobody_is_in_two_unfinished_campaigns(manager, campaign, scored_customers):
    other = f"{URL}/{manager.post(URL, json=PLAN).json()['id']}"
    ids = [str(record.customer.id) for record in scored_customers[:4]]
    added = manager.post(f"{other}/customers", json={"customer_ids": ids})
    assert added.json() == {"added": 1}
    # Nobody available: starting an empty campaign makes no sense.
    empty = f"{URL}/{manager.post(URL, json=PLAN).json()['id']}"
    assert manager.patch(empty, json={"status": "active"}).status_code == 409


def test_contact_needs_a_started_campaign_and_an_approved_message(manager, campaign):
    first, second, _ = members(manager, campaign)
    approve(manager, first)
    assert "Start the campaign" in contact(manager, first).text
    assert manager.patch(campaign, json={"status": "active"}).status_code == 200
    assert "Approve the recommendation" in contact(manager, second).text
    done = contact(manager, first).json()
    assert done["action_status"] == "contacted"
    assert done["contacted_at"] is not None
    listed = manager.get(campaign).json()
    assert (listed["customers"], listed["contacted"]) == (3, 1)


def test_estimates_and_observations_stay_apart(manager, campaign):
    manager.patch(campaign, json={"status": "active"})
    found = members(manager, campaign)
    for member in found[:2]:
        approve(manager, member)
        contact(manager, member)
    today = datetime.now(UTC).date() - timedelta(days=1)
    results = [("accepted", True), ("declined", False)]
    for member, (response, retained) in zip(found, results, strict=False):
        body = {"customer_response": response, "retained": retained, "observed_on": str(today)}
        url = f"/api/v1/campaign-customers/{member['id']}/outcome"
        assert manager.put(url, json=body).json()["outcome"] == body

    result = manager.get(f"{campaign}/performance").json()
    estimate, observed = result["estimated"], result["observed"]
    total = sum(Decimal(member["estimated_monthly_loss"]) for member in found)
    assert Decimal(estimate["estimated_monthly_loss"]) == total
    assert observed["contacted"] == 2
    assert observed["responses"] == {"accepted": 1, "declined": 1}
    assert (observed["retained"], observed["left"], observed["not_known_yet"]) == (1, 1, 0)
    assert observed["retained_monthly_revenue"] == found[0]["monthly_charges"]
    assert "do not prove" in result["note"]


def test_an_outcome_can_be_corrected_but_not_invented(manager, campaign):
    member = members(manager, campaign)[0]
    url = f"/api/v1/campaign-customers/{member['id']}/outcome"
    body = {"customer_response": "no_answer", "observed_on": "2026-03-05"}
    assert manager.put(url, json=body).status_code == 409
    manager.patch(campaign, json={"status": "active"})
    approve(manager, member)
    contact(manager, member)
    assert manager.put(url, json=body | {"observed_on": "2999-01-01"}).status_code == 422
    assert manager.put(url, json=body).json()["outcome"]["retained"] is None
    # Whether a customer stayed is often known only after the campaign.
    manager.patch(campaign, json={"status": "completed"})
    assert manager.put(url, json=body | {"retained": True}).json()["outcome"]["retained"] is True


def test_a_completed_campaign_is_closed(manager, campaign):
    member = members(manager, campaign)[0]
    assert manager.patch(campaign, json={"status": "completed"}).status_code == 409
    manager.patch(campaign, json={"status": "active"})
    manager.patch(campaign, json={"status": "completed"})
    assert manager.patch(campaign, json={"name": "Another name"}).status_code == 409
    assert manager.post(f"{campaign}/customers", json={"highest_loss": 1}).status_code == 409
    assert manager.delete(f"/api/v1/campaign-customers/{member['id']}").status_code == 409


def test_only_planned_customers_can_be_removed(manager, campaign):
    first, second, _ = members(manager, campaign)
    assert manager.delete(f"/api/v1/campaign-customers/{first['id']}").status_code == 204
    manager.patch(campaign, json={"status": "active"})
    approve(manager, second)
    contact(manager, second)
    assert manager.delete(f"/api/v1/campaign-customers/{second['id']}").status_code == 409


def test_assigning_tells_the_manager(admin, campaign, add_user, sign_in):
    member = members(admin, campaign)[0]
    url = f"/api/v1/campaign-customers/{member['id']}"
    helper = sign_in(RoleName.MANAGER)
    helper_id = helper.get("/api/v1/users/me").json()["id"]
    assert admin.patch(url, json={"manager_id": helper_id}).json()["manager"]["id"] == helper_id
    [message] = [
        item
        for item in helper.get("/api/v1/notifications").json()["items"]
        if item["kind"] == "assigned"
    ]
    assert member["external_id"] in message["message"]
    analyst_id = str(add_user(RoleName.ANALYST).id)
    assert admin.patch(url, json={"manager_id": analyst_id}).status_code == 422
    assert admin.patch(url, json={"manager_id": None}).json()["manager"] is None


def test_an_analyst_plans_but_does_not_act(analyst, campaign):
    member = members(analyst, campaign)[0]
    url = f"/api/v1/campaign-customers/{member['id']}"
    assert contact(analyst, member).status_code == 403
    assert analyst.delete(url).status_code == 403
    assert analyst.put(f"{url}/outcome", json={}).status_code == 403
    assert len(analyst.get("/api/v1/managers").json()) >= 1


@pytest.mark.parametrize(
    "body",
    [{}, {"highest_loss": 0}, {"highest_loss": 5, "customer_ids": []}, {"segment_id": 1}],
)
def test_customers_are_chosen_in_one_way(manager, campaign, body):
    assert manager.post(f"{campaign}/customers", json=body).status_code == 422


def test_dates_must_be_in_order(manager, campaign):
    assert manager.post(URL, json=PLAN | {"ends_on": "2026-02-01"}).status_code == 422
    assert manager.patch(campaign, json={"starts_on": "2026-05-01"}).status_code == 422
