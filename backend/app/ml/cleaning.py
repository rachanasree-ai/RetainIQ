"""Turn a validated raw frame into a typed, consistently named one.

Only fixed rules live here: nothing is calculated from the data as a whole. Steps that learn
from data (medians, scaling, encoding) belong to the model pipeline, which is fitted on
training rows only. That separation is what prevents data leakage.
"""

from dataclasses import dataclass

import pandas as pd

from app.ml import schema


@dataclass(frozen=True)
class CleaningReport:
    rows_in: int
    rows_out: int
    exact_duplicates_removed: int
    new_customer_total_charges_set_to_zero: int
    missing_values_remaining: dict[str, int]


def clean(frame: pd.DataFrame) -> tuple[pd.DataFrame, CleaningReport]:
    """Clean a frame that has already passed validation. The input is not modified."""
    known_columns = [name for name in frame.columns if name in schema.RENAME_MAP]
    unique_rows = frame.drop_duplicates()
    cleaned = unique_rows[known_columns].rename(columns=schema.RENAME_MAP).reset_index(drop=True)

    cleaned["senior_citizen"] = cleaned["senior_citizen"].map({"0": "No", "1": "Yes"})
    for column in schema.NUMERIC_COLUMNS:
        cleaned[column.name] = pd.to_numeric(cleaned[column.name])

    # A customer in month 0 has not been billed yet, so a blank total is really zero.
    not_billed_yet = cleaned["total_charges"].isna() & cleaned["tenure_months"].eq(0)
    cleaned.loc[not_billed_yet, "total_charges"] = 0.0

    if schema.TARGET in cleaned.columns:
        cleaned[schema.TARGET] = cleaned[schema.TARGET].map({"No": 0, "Yes": 1})

    missing = cleaned.isna().sum()
    report = CleaningReport(
        rows_in=len(frame),
        rows_out=len(cleaned),
        exact_duplicates_removed=len(frame) - len(unique_rows),
        new_customer_total_charges_set_to_zero=int(not_billed_yet.sum()),
        missing_values_remaining={name: int(n) for name, n in missing.items() if n > 0},
    )
    return cleaned, report
