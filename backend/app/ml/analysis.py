"""Exploratory statistics: how churn differs between groups of customers."""

import pandas as pd
from scipy.stats import binomtest
from scipy.stats.contingency import association

from app.ml import schema

TENURE_EDGES = [-1, 6, 12, 24, 48, float("inf")]
TENURE_LABELS = ["0-6", "7-12", "13-24", "25-48", "49+"]


def tenure_band(tenure_months: pd.Series) -> pd.Series:
    return pd.cut(tenure_months, bins=TENURE_EDGES, labels=TENURE_LABELS)


def churn_rate_by(frame: pd.DataFrame, group: pd.Series) -> pd.DataFrame:
    """Churn rate per group with a 95% Wilson interval, so small groups show their uncertainty."""
    table = frame[schema.TARGET].groupby(group, observed=True).agg(customers="size", churned="sum")
    table["churn_rate"] = table["churned"] / table["customers"]
    intervals = [
        binomtest(int(row.churned), int(row.customers)).proportion_ci(method="wilson")
        for row in table.itertuples()
    ]
    table["ci_low"] = [interval.low for interval in intervals]
    table["ci_high"] = [interval.high for interval in intervals]
    return table


def association_with_churn(frame: pd.DataFrame) -> pd.Series:
    """Cramer's V for every categorical feature: 0 means unrelated to churn, 1 means identical."""
    scores = {
        name: association(pd.crosstab(frame[name], frame[schema.TARGET]), method="cramer")
        for name in schema.CATEGORICAL_FEATURES
    }
    return pd.Series(scores, name="cramers_v").sort_values(ascending=False)


def churn_rate_grid(frame: pd.DataFrame, *, min_customers: int = 30) -> pd.DataFrame:
    """Churn rate by contract and tenure band. Cells with too few customers are left empty."""
    grouped = frame.groupby(["contract", tenure_band(frame["tenure_months"])], observed=False)
    cells = grouped[schema.TARGET].agg(["size", "mean"])
    return cells["mean"].where(cells["size"] >= min_customers).unstack()


def monthly_revenue(frame: pd.DataFrame) -> dict[str, float]:
    """Monthly charges of all customers, and of those who left."""
    total = float(frame["monthly_charges"].sum())
    lost = float(frame.loc[frame[schema.TARGET] == 1, "monthly_charges"].sum())
    return {"total": total, "churned": lost, "churned_share": lost / total}
