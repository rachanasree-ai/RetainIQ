import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from app.ml.features import EXCLUDED, SOURCE_FEATURE, TENURE, build_preprocessor


def test_every_encoded_column_can_be_traced_to_its_feature(customers):
    encoded = build_preprocessor().fit_transform(customers)
    assert set(encoded.columns) == set(SOURCE_FEATURE)
    assert not encoded.isna().any().any()


def test_no_internet_service_is_merged_into_no(customers):
    offline = customers.head(1).assign(
        internet_service="No", tech_support="No internet service", multiple_lines="No phone service"
    )
    encoded = build_preprocessor().fit(customers).transform(offline).iloc[0]
    assert encoded["internet_service_No"] == 1
    assert encoded["tech_support_No"] == 1
    assert encoded["multiple_lines_No"] == 1


def test_excluded_columns_cannot_change_a_prediction(customers):
    model = make_pipeline(build_preprocessor(), LogisticRegression())
    model.fit(customers, customers["churn"])
    changed = customers.assign(**{name: None for name in EXCLUDED})
    assert np.array_equal(model.predict_proba(customers), model.predict_proba(changed))


def test_missing_values_are_filled_from_the_rows_used_for_fitting():
    """Leakage check: new customers must not influence how they are filled or scaled."""
    frame = pd.DataFrame({"tenure_months": [10.0, 20.0, 30.0]})
    tenure_steps = build_preprocessor()["encode"].transformers[1][1]
    tenure_steps.fit(frame)
    unknown_beside_extreme = pd.DataFrame({"tenure_months": [np.nan, 600.0]})
    known = pd.DataFrame({"tenure_months": [20.0]})
    filled = np.asarray(tenure_steps.transform(unknown_beside_extreme))[0, 0]
    assert filled == pytest.approx(np.asarray(tenure_steps.transform(known))[0, 0])


@pytest.mark.parametrize("missing", [None, np.nan, pd.NA])
def test_missing_categories_do_not_break_scoring(customers, missing):
    fitted = build_preprocessor().fit(customers)
    gaps = customers.head(2).assign(contract=missing, **{TENURE: np.nan})
    encoded = fitted.transform(gaps)
    assert encoded.filter(like="contract_").sum(axis=1).tolist() == [1, 1]
