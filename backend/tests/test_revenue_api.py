"""Revenue figures, compared with sums worked out by hand."""

from datetime import UTC, datetime, timedelta

import pytest

from app.models import Customer, CustomerPrediction, Subscription

NOW = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def portfolio(session, active_model):
    """A: 100 x 0.80, B: 50 x 0.10, C: 30 not scored. D has left and E is deleted."""

    def add(name, charge, *scores, status="active", deleted=None, plan="DSL"):
        customer = Customer(
            external_id=name, status=status, data_source="import", deleted_at=deleted
        )
        customer.subscriptions = [
            Subscription(internet_service=plan, service_options={}, monthly_charges=charge)
        ]
        session.add(customer)
        session.flush()
        for day, (probability, category) in enumerate(scores):
            session.add(
                CustomerPrediction(
                    customer_id=customer.id,
                    model_version_id=active_model.id,
                    churn_probability=probability,
                    risk_category=category,
                    contact_recommended=False,
                    monthly_charges_at_scoring=charge,
                    input_features={},
                    contributions={},
                    predicted_at=NOW + timedelta(days=day),
                )
            )

    # A's first score must be ignored: only the newest one counts.
    add("A", 100, (0.2, "Low"), (0.8, "High"), plan="Fiber optic")
    add("B", 50, (0.1, "Low"))
    add("C", 30)
    add("D", 1000, (0.9, "High"), status="churned")
    add("E", 1000, (0.9, "High"), deleted=NOW)
    session.commit()


def test_summary_separates_expected_loss_from_high_risk_revenue(manager, portfolio):
    summary = manager.get("/api/v1/revenue/summary").json()
    assert summary.pop("assumptions")
    assert summary == {
        "customers": 3,
        "scored_customers": 2,
        "monthly_revenue": "180.00",
        "unscored_revenue": "30.00",
        "expected_monthly_loss": "85.00",  # 100 x 0.8 + 50 x 0.1
        "high_risk_customers": 1,
        "high_risk_revenue": "100.00",
    }


@pytest.mark.parametrize("group", ["plan", "contract", "payment_method", "risk"])
def test_groups_add_up_to_the_summary(manager, portfolio, group):
    rows = manager.get("/api/v1/revenue/exposure", params={"group_by": group}).json()
    assert sum(float(row["monthly_revenue"]) for row in rows) == 180
    assert sum(float(row["expected_monthly_loss"]) for row in rows) == 85


def test_exposure_starts_with_the_largest_expected_loss(manager, portfolio):
    rows = manager.get("/api/v1/revenue/exposure", params={"group_by": "plan"}).json()
    assert [(row["group"], row["expected_monthly_loss"]) for row in rows] == [
        ("Fiber optic", "80.00"),
        ("DSL", "5.00"),
    ]


def test_priorities_rank_by_expected_loss_and_skip_unscored(manager, portfolio):
    page = manager.get("/api/v1/revenue/priorities").json()
    assert page["total"] == 2
    ranked = [(row["external_id"], row["expected_monthly_loss"]) for row in page["items"]]
    assert ranked == [("A", "80.00"), ("B", "5.00")]


def test_an_empty_database_gives_zeros(manager):
    summary = manager.get("/api/v1/revenue/summary").json()
    assert summary["customers"] == 0
    assert summary["expected_monthly_loss"] == "0.00"
