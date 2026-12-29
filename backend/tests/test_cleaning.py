import pandas as pd

from app.ml import schema
from app.ml.cleaning import clean


def test_columns_are_renamed_and_typed(make_raw):
    cleaned, _ = clean(make_raw({"SeniorCitizen": "1", "Churn": "Yes"}))
    assert set(cleaned.columns) == set(schema.RENAME_MAP.values())
    assert cleaned.loc[0, "senior_citizen"] == "Yes"
    assert cleaned.loc[0, "churn"] == 1
    assert cleaned.loc[0, "tenure_months"] == 12
    assert cleaned.loc[0, "monthly_charges"] == 50.0


def test_blank_total_is_zero_only_for_a_customer_not_billed_yet(make_raw):
    cleaned, report = clean(
        make_raw(
            {"tenure": "0", "TotalCharges": None},
            {"tenure": "5", "TotalCharges": None},
        )
    )
    assert cleaned.loc[0, "total_charges"] == 0.0
    assert pd.isna(cleaned.loc[1, "total_charges"])
    assert report.new_customer_total_charges_set_to_zero == 1
    assert report.missing_values_remaining == {"total_charges": 1}


def test_exact_copies_are_removed_but_lookalike_customers_are_kept(make_raw):
    twin = {"customerID": "0009-TWINS"}
    cleaned, report = clean(make_raw(twin, twin, {"customerID": "0010-OTHER"}))
    assert list(cleaned["customer_id"]) == ["0009-TWINS", "0010-OTHER"]
    assert report.exact_duplicates_removed == 1


def test_unexpected_columns_are_dropped_and_input_is_untouched(make_raw):
    raw = make_raw().assign(Notes="call back")
    before = raw.copy()
    cleaned, _ = clean(raw)
    assert "Notes" not in cleaned.columns
    pd.testing.assert_frame_equal(raw, before)


def test_unlabelled_customers_can_be_cleaned(make_raw):
    cleaned, _ = clean(make_raw().drop(columns="Churn"))
    assert schema.TARGET not in cleaned.columns
