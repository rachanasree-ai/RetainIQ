"""Customers: create, find, change, delete, import and export."""

import io

import pandas as pd
import pytest
from sqlalchemy import func, select

from app.ml import schema
from app.models import AuditLog, Customer, Subscription

URL = "/api/v1/customers"
JOBS = "/api/v1/ingestion/jobs"


def upload(client, frame: pd.DataFrame | bytes, name="customers.csv"):
    content = frame if isinstance(frame, bytes) else frame.to_csv(index=False).encode()
    return client.post(JOBS, files={"file": (name, content, "text/csv")})


def ids(response) -> list[str]:
    return [item["external_id"] for item in response.json()["items"]]


def test_a_customer_can_be_created_and_read(manager, new_customer):
    created = manager.post(URL, json=new_customer())
    assert created.status_code == 201
    customer = manager.get(f"{URL}/{created.json()['id']}").json()
    assert customer["subscription"]["monthly_charges"] == "80.50"
    assert customer["data_source"] == "manual"
    assert customer["latest_prediction"] is None


def test_an_id_is_unique_until_the_customer_is_deleted(analyst, new_customer):
    first = analyst.post(URL, json=new_customer()).json()["id"]
    assert analyst.post(URL, json=new_customer()).status_code == 409
    assert analyst.delete(f"{URL}/{first}").status_code == 204
    assert analyst.get(f"{URL}/{first}").status_code == 404
    assert analyst.post(URL, json=new_customer()).status_code == 201
    assert analyst.get(URL).json()["total"] == 1


@pytest.mark.parametrize(
    "body",
    [
        {"external_id": "=1+1"},
        {"external_id": "A", "unknown_field": 1},
        {"external_id": "A", "plan": {"monthly_charges": "-1"}},
        {"external_id": "A", "plan": {"contract_type": "Weekly"}},
        {"external_id": "A", "plan": {"internet_service": "No"}},  # yet streaming is on
        {
            "external_id": "A",
            "plan": {"service_options": {"phone_service": False, "multiple_lines": True}},
        },
    ],
)
def test_invalid_customers_are_refused(manager, new_customer, body):
    assert manager.post(URL, json=new_customer(**body)).status_code == 422


def test_a_plan_change_keeps_the_old_plan(manager, new_customer, session):
    customer = manager.post(URL, json=new_customer()).json()
    plan = new_customer(plan={"contract_type": "Two year"})["subscription"]
    changed = manager.patch(f"{URL}/{customer['id']}", json={"subscription": plan}).json()
    assert changed["subscription"]["contract_type"] == "Two year"
    assert changed["gender"] == "Female"  # not sent, so not changed
    plans = session.execute(select(Subscription.contract_type, Subscription.is_current))
    assert {tuple(row) for row in plans} == {("Month-to-month", False), ("Two year", True)}


def test_changes_are_audited_with_the_person(manager, new_customer, session):
    customer = manager.post(URL, json=new_customer()).json()["id"]
    manager.patch(f"{URL}/{customer}", json={"status": "churned"})
    entry = session.scalars(select(AuditLog).order_by(AuditLog.id.desc())).first()
    assert (entry.action, entry.entity_id) == ("update", customer)
    assert entry.changes == {"status": "churned"}
    assert str(entry.user_id) == manager.get("/api/v1/users/me").json()["id"]


def test_search_filter_sort_and_pages(manager, new_customer):
    for name, charge, contract in [("AB_1", 10, "One year"), ("ABX1", 30, "One year")]:
        plan = {"monthly_charges": charge, "contract_type": contract}
        manager.post(URL, json=new_customer(name, plan=plan))
    manager.post(URL, json=new_customer("ZZ", plan={"monthly_charges": 20}))

    assert ids(manager.get(URL)) == ["AB_1", "ABX1", "ZZ"]
    assert ids(manager.get(URL, params={"search": "b_"})) == ["AB_1"]  # _ is not a wildcard
    assert ids(manager.get(URL, params={"contract": "Month-to-month"})) == ["ZZ"]
    assert ids(manager.get(URL, params={"risk": "High"})) == []
    page = manager.get(URL, params={"sort": "-monthly_charges", "page_size": 2, "page": 2})
    assert ids(page) == ["AB_1"]
    assert page.json()["total"] == 3
    assert manager.get(URL, params={"sort": "password"}).status_code == 422
    assert manager.get(URL, params={"page_size": 1000}).status_code == 422


def test_import_then_export_gives_the_same_file(analyst, make_raw):
    raw = make_raw(
        {"Churn": "Yes"},
        {"InternetService": "No"} | dict.fromkeys(schema.INTERNET_ADDONS_RAW, schema.NO_INTERNET),
        {"PhoneService": "No", "MultipleLines": schema.NO_PHONE},
        {"tenure": "0", "TotalCharges": ""},
        {"Partner": "", "Contract": "", "SeniorCitizen": "1"},
    )
    result = upload(analyst, raw)
    assert result.status_code == 201, result.text
    assert (result.json()["rows_added"], result.json()["rows_skipped"]) == (5, 0)
    assert analyst.get(f"{JOBS}/{result.json()['id']}").json() == result.json()

    exported = analyst.get(f"{URL}/export")
    assert exported.headers["content-type"].startswith("text/csv")
    back = pd.read_csv(io.StringIO(exported.text), dtype="str", keep_default_na=False)
    numbers = ["tenure", "MonthlyCharges", "TotalCharges"]
    other = [name for name in raw.columns if name not in numbers]
    pd.testing.assert_frame_equal(back[other], raw[other], check_dtype=False)
    # A new customer (tenure 0) has paid nothing, so cleaning turns the blank total into 0.
    expected = raw[numbers].replace("", "0").astype(float)
    pd.testing.assert_frame_equal(back[numbers].astype(float), expected)


def test_importing_again_skips_known_customers(analyst, make_raw):
    upload(analyst, make_raw({}, {}))
    result = upload(analyst, make_raw({"MonthlyCharges": "99"}, {}, {})).json()
    assert (result["rows_added"], result["rows_skipped"]) == (1, 2)
    first = analyst.get(URL, params={"search": "0000-"}).json()["items"][0]
    assert first["subscription"]["monthly_charges"] == "50.00"  # not overwritten


def test_a_bad_file_imports_nothing_and_lists_every_problem(analyst, make_raw, session):
    raw = make_raw({}, {"customerID": "=cmd"}, {"MonthlyCharges": ""}, {"Contract": "Weekly"})
    response = upload(analyst, raw)
    assert response.status_code == 422
    details = response.json()["error"]["details"]
    rules = {issue["rule"] for issue in details["issues"] if issue["severity"] == "error"}
    assert rules == {"invalid_id", "missing_price", "unknown_category"}
    assert session.scalar(select(func.count()).select_from(Customer)) == 0
    assert analyst.get(f"{JOBS}/{details['job_id']}").json()["status"] == "failed"


@pytest.mark.parametrize("content", [b"", b"\xff\xfe\x00bad", b"a,b\n1,2\n", b"customerID\n"])
def test_files_that_are_not_customer_data_are_refused(analyst, content):
    assert upload(analyst, content).status_code == 422


def test_uploads_are_limited_in_type_and_size(analyst, client, make_raw):
    assert upload(analyst, make_raw(), "data.xlsx").status_code == 422
    client.app.state.settings = client.app.state.settings.model_copy(update={"max_upload_mb": 1})
    assert upload(analyst, b"x" * (1024 * 1024 + 1)).status_code == 413  # just over
    assert upload(analyst, b"x" * (3 * 1024 * 1024)).status_code == 413  # stopped before reading
