"""Segments, monitoring, reports, notifications and risk limits."""

import csv
import io
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import update

from app.ml import drift
from app.ml.drift import DriftLevel
from app.ml.segmentation import SegmentationError, find_groups
from app.models import CustomerPrediction, RoleName, Subscription

BATCH = "/api/v1/predictions/batch"


def three_groups(size: int) -> pd.DataFrame:
    random = np.random.default_rng(1)
    centers = [(5, 25), (60, 25), (60, 100)]
    return pd.DataFrame(
        np.vstack([random.normal(center, 2, (size, 2)) for center in centers]),
        columns=["tenure_months", "monthly_charges"],
    ).clip(lower=0)


# Segments


def test_clear_groups_are_found_and_named():
    groups = find_groups(three_groups(60), seed=42)
    assert len(groups.names) == 3
    assert "Newer customers, smaller bills" in groups.names
    assert "Long-standing customers, larger bills" in groups.names
    assert groups.separation > 0.8
    assert groups.stability == pytest.approx(1)


def test_groups_with_the_same_words_also_show_numbers():
    table = three_groups(60)
    table.loc[len(table) : len(table) + 60] = 0
    more = pd.DataFrame({"tenure_months": [60.0] * 60, "monthly_charges": [200.0] * 60})
    names = find_groups(pd.concat([three_groups(60), more]), seed=42).names
    assert len(set(names)) == len(names)
    assert any("about" in name for name in names)


def test_segments_are_refused_without_enough_variety():
    with pytest.raises(SegmentationError, match="at least"):
        find_groups(three_groups(5), seed=1)
    same = pd.DataFrame({"tenure_months": [5] * 200, "monthly_charges": [20] * 200})
    with pytest.raises(SegmentationError, match="similar"):
        find_groups(same, seed=1)


def test_segments_cover_every_active_customer_once(analyst, scored_customers):
    assert analyst.get("/api/v1/segments").json() is None
    first = analyst.post("/api/v1/segments/runs")
    assert first.status_code == 201, first.text
    again = analyst.post("/api/v1/segments/runs").json()
    assert analyst.get("/api/v1/segments").json() == again
    summary = analyst.get("/api/v1/revenue/summary").json()
    profiles = [segment["profile"] for segment in again["segments"]]
    assert sum(profile["customers"] for profile in profiles) == summary["customers"]
    revenue = sum(Decimal(profile["monthly_revenue"]) for profile in profiles)
    assert revenue == Decimal(summary["monthly_revenue"])
    segment = again["segments"][0]
    listed = analyst.get("/api/v1/customers", params={"segment_id": segment["id"]}).json()
    assert listed["total"] == segment["profile"]["customers"]


def test_a_manager_sees_segments_but_does_not_make_them(manager):
    assert manager.get("/api/v1/segments").status_code == 200
    assert manager.post("/api/v1/segments/runs").status_code == 403


# Monitoring


def inputs(size: int, contract: str) -> pd.DataFrame:
    row = dict.fromkeys(drift.MODEL_CATEGORIES, "No") | {
        "contract": contract,
        "tenure_months": 10,
        "churn_probability": 0.3,
    }
    return pd.DataFrame([row] * size)


def test_drift_is_zero_for_the_same_customers_and_large_for_others():
    before = inputs(100, "One year")
    assert all(item.psi == 0 for item in drift.compare(before, before))
    now = pd.concat([inputs(50, "One year"), inputs(50, "Month-to-month")])
    worst = drift.compare(before, now)[0]
    assert (worst.feature, worst.level) == ("contract", DriftLevel.DRIFT)
    assert worst.now == {"One year": 0.5, "Month-to-month": 0.5}


def test_missing_values_count_as_a_value():
    now = inputs(100, "One year")
    now["tenure_months"] = None
    worst = drift.compare(inputs(100, "One year"), now)[0]
    assert worst.feature == "tenure_months"
    assert worst.now["Not known"] == 1


@pytest.mark.parametrize(("psi", "level"), [(0.09, "stable"), (0.1, "watch"), (0.25, "drift")])
def test_drift_levels(psi, level):
    assert drift.level_of(psi) == level


def test_drift_needs_two_runs_and_then_warns_once(admin, analyst, scored_customers, session):
    assert analyst.get("/api/v1/monitoring/drift").json()["level"] is None
    analyst.post(BATCH)
    stable = analyst.get("/api/v1/monitoring/drift").json()
    assert stable["level"] == "stable"
    assert analyst.get("/api/v1/notifications").json()["unread"] == 0

    session.execute(update(Subscription).values(contract_type="Month-to-month", tenure_months=1))
    session.commit()
    analyst.post(BATCH)
    analyst.post(BATCH)
    changed = analyst.get("/api/v1/monitoring/drift").json()
    assert changed["level"] == "drift"
    assert {"contract", "tenure_months"} <= {
        item["feature"] for item in changed["features"] if item["level"] == "drift"
    }
    kinds = [item["kind"] for item in analyst.get("/api/v1/notifications").json()["items"]]
    assert kinds == ["drift"]
    advice = analyst.get("/api/v1/monitoring/health").json()["advice"]
    assert any("changed a lot" in text for text in advice)


def test_health_compares_scores_with_customers_who_left(admin, scored_customers):
    left = scored_customers[0]
    admin.patch(f"/api/v1/customers/{left.customer.id}", json={"status": "churned"})
    health = admin.get("/api/v1/monitoring/health").json()
    assert health["left_after_scoring"] == 1
    assert health["left_and_flagged"] == int(left.prediction.contact_recommended)
    assert health["scored_by_this_model"] == health["active_customers"]


def test_health_without_a_model(admin, new_customer):
    admin.post("/api/v1/customers", json=new_customer())
    health = admin.get("/api/v1/monitoring/health").json()
    assert (health["model_version"], health["scored_by_this_model"]) == (None, 0)
    assert "No model is in use" in health["advice"][0]


def test_monitoring_is_not_for_managers(manager):
    assert manager.get("/api/v1/monitoring/drift").status_code == 403
    assert manager.get("/api/v1/monitoring/health").status_code == 403


# Reports


def report(client, kind: str, **days) -> list[dict]:
    response = client.get(f"/api/v1/reports/{kind}", params=days)
    assert response.status_code == 200, response.text
    return list(csv.DictReader(io.StringIO(response.text)))


def test_reports_agree_with_the_figures_on_screen(manager, scored_customers):
    summary = manager.get("/api/v1/revenue/summary").json()
    risk = report(manager, "risk")
    assert len(risk) == summary["scored_customers"]
    assert risk[0]["customer_id"] == scored_customers[0].customer.external_id
    everyone = next(row for row in report(manager, "revenue") if row["group_type"] == "all")
    assert everyone["monthly_revenue"] == summary["monthly_revenue"]
    assert everyone["high_risk_revenue"] == summary["high_risk_revenue"]
    # Adding rounded amounts may differ from rounding the sum by half a cent per customer.
    gap = Decimal(everyone["expected_monthly_loss"]) - Decimal(summary["expected_monthly_loss"])
    assert abs(gap) <= Decimal("0.005") * len(risk)


def test_a_report_only_covers_the_chosen_days(manager, scored_customers, session):
    old = scored_customers[0]
    session.execute(
        update(CustomerPrediction)
        .where(CustomerPrediction.id == old.prediction.id)
        .values(predicted_at=datetime(2026, 1, 31, 23, 59, tzinfo=UTC))
    )
    session.commit()
    [row] = report(manager, "risk", first_day="2026-01-31", last_day="2026-01-31")
    assert row["customer_id"] == old.customer.external_id
    empty = manager.get("/api/v1/reports/risk", params={"last_day": "2026-01-30"})
    assert empty.status_code == 404
    assert "No customer was scored in this period" in empty.text
    assert "Choose days from 31 Jan 2026 to" in empty.text
    tomorrow = str(datetime.now(UTC).date() + timedelta(days=1))
    later = manager.get("/api/v1/reports/revenue", params={"first_day": tomorrow})
    assert later.status_code == 404


def test_a_report_without_any_score_says_what_to_do(manager):
    response = manager.get("/api/v1/reports/risk")
    assert response.status_code == 404
    assert "Score the customers first" in response.text


def test_the_model_report_lists_measured_results(manager, active_model, scored_customers):
    rows = report(manager, "model")
    assert {row["model_version"] for row in rows} == {active_model.version}
    assert all(row["in_use"] == "yes" and int(row["scores_made_in_period"]) > 0 for row in rows)
    assert "pr_auc" in {row["measure"] for row in rows}


def test_reports_refuse_wrong_requests(manager):
    days = {"first_day": "2026-02-01", "last_day": "2026-01-01"}
    assert manager.get("/api/v1/reports/risk", params=days).status_code == 422
    assert manager.get("/api/v1/reports/salaries").status_code == 422


# Notifications


def test_high_risk_and_failed_imports_are_reported(sign_in, analyst, scored_customers):
    admin, manager = sign_in(RoleName.ADMIN), sign_in(RoleName.MANAGER)
    limits = {"medium_from": 0.2, "high_from": 0.4}  # nobody invented here reaches 0.7
    admin.put("/api/v1/settings/risk-thresholds", json=limits)
    run = analyst.post(BATCH).json()
    assert run["newly_high_risk"] > 0
    [message] = manager.get("/api/v1/notifications").json()["items"]
    assert message["message"].startswith(str(run["newly_high_risk"]))
    analyst.post("/api/v1/ingestion/jobs", files={"file": ("bad.csv", b"a,b\n1,2\n")})
    assert {i["kind"] for i in admin.get("/api/v1/notifications").json()["items"]} == {
        "high_risk",
        "failed_import",
    }
    assert analyst.get("/api/v1/notifications").json()["items"][0]["kind"] == "failed_import"


def test_people_only_reach_their_own_notifications(sign_in):
    analyst, other = sign_in(RoleName.ANALYST), sign_in(RoleName.ANALYST)
    for name in ("one.csv", "two.csv"):
        analyst.post("/api/v1/ingestion/jobs", files={"file": (name, b"a,b\n1,2\n")})
    mine = analyst.get("/api/v1/notifications").json()
    assert mine["unread"] == 2
    url = f"/api/v1/notifications/{mine['items'][0]['id']}/read"
    assert other.get("/api/v1/notifications").json()["total"] == 0
    assert other.post(url).status_code == 404
    assert analyst.post(url).status_code == 204
    assert analyst.get("/api/v1/notifications").json()["unread"] == 1
    assert analyst.post("/api/v1/notifications/read-all").status_code == 204
    assert analyst.get("/api/v1/notifications").json()["unread"] == 0


# Risk limits


def test_new_limits_apply_from_the_next_scoring(admin, scored_customers):
    url = "/api/v1/settings/risk-thresholds"
    before = admin.get(url).json()
    assert (before["medium_from"], before["high_from"]) == (0.3, 0.7)
    changed = admin.put(url, json={"medium_from": 0.01, "high_from": 0.02}).json()
    assert changed == admin.get(url).json() == before | {"medium_from": 0.01, "high_from": 0.02}
    counts = admin.get("/api/v1/revenue/summary").json()
    assert counts["high_risk_customers"] < counts["customers"]
    run = admin.post(BATCH).json()
    assert run["risk_counts"]["High"] > counts["high_risk_customers"]


@pytest.mark.parametrize(
    "body", [{"medium_from": 0.7, "high_from": 0.3}, {"medium_from": 0, "high_from": 0.5}, {}]
)
def test_impossible_limits_are_refused(admin, body):
    assert admin.put("/api/v1/settings/risk-thresholds", json=body).status_code == 422


def test_only_an_administrator_changes_limits(analyst):
    body = {"medium_from": 0.2, "high_from": 0.6}
    assert analyst.put("/api/v1/settings/risk-thresholds", json=body).status_code == 403
