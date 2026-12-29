import pandas as pd
import pytest

from app.ml import analysis, schema
from app.ml.cleaning import clean


def test_churn_rate_by_group_counts_and_interval():
    frame = pd.DataFrame({"plan": ["a"] * 10 + ["b"] * 10, "churn": [1] * 5 + [0] * 15})
    table = analysis.churn_rate_by(frame, frame["plan"])
    assert table.loc["a", ["customers", "churned", "churn_rate"]].tolist() == [10, 5, 0.5]
    assert table.loc["a", "ci_low"] == pytest.approx(0.2366, abs=1e-4)
    assert table.loc["a", "ci_high"] == pytest.approx(0.7634, abs=1e-4)
    assert table.loc["b", "churn_rate"] == 0


def test_tenure_bands_include_both_edges():
    bands = analysis.tenure_band(pd.Series([0, 6, 7, 12, 13, 48, 49, 72]))
    assert bands.tolist() == ["0-6", "0-6", "7-12", "7-12", "13-24", "25-48", "49+", "49+"]


def test_association_ranks_the_related_feature_first(make_raw):
    rows = [
        {
            "Contract": "Month-to-month" if number % 2 else "Two year",
            "Churn": "Yes" if number % 2 else "No",
            "gender": "Male" if number % 4 < 2 else "Female",
        }
        for number in range(40)
    ]
    frame, _ = clean(make_raw(*rows))
    varied = frame.loc[:, ["contract", "gender", schema.TARGET]]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(schema, "CATEGORICAL_FEATURES", ["gender", "contract"])
        scores = analysis.association_with_churn(varied)
    assert scores.index[0] == "contract"
    assert scores["contract"] == pytest.approx(1)
    assert scores["gender"] == pytest.approx(0)


def test_small_cells_are_hidden_in_the_grid():
    frame = pd.DataFrame(
        {
            "contract": ["One year"] * 30 + ["Two year"] * 29,
            "tenure_months": 3,
            "churn": [1, 0] * 29 + [0],
        }
    )
    grid = analysis.churn_rate_grid(frame, min_customers=30)
    assert grid.loc["One year", "0-6"] == 0.5
    assert pd.isna(grid.loc["Two year", "0-6"])


def test_revenue_of_churned_customers():
    frame = pd.DataFrame({"monthly_charges": [30.0, 70.0], "churn": [1, 0]})
    assert analysis.monthly_revenue(frame) == {"total": 100, "churned": 30, "churned_share": 0.3}
