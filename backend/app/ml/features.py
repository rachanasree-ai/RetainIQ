"""Choose the model's inputs and turn them into numbers.

Left out on purpose (see docs/model/TRAINING_RESULTS.md for the measurements):
- total_charges: almost exactly tenure x monthly charge
- monthly_charges: almost fully determined by the services the customer has
- gender, senior_citizen: personal traits that added no useful accuracy
"""

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

from app.ml import schema

TENURE = "tenure_months"
EXCLUDED = {"total_charges", "monthly_charges", "gender", "senior_citizen"}
MODEL_CATEGORIES = {
    column.name: [v for v in column.allowed if v not in (schema.NO_INTERNET, schema.NO_PHONE)]
    for column in schema.CATEGORICAL_COLUMNS
    if column.name not in EXCLUDED
}
MODEL_FEATURES = [*MODEL_CATEGORIES, TENURE]

# Which feature each encoded column came from, such as "contract_One year" -> "contract".
SOURCE_FEATURE = {
    f"{name}_{value}": name for name, values in MODEL_CATEGORIES.items() for value in values
} | {TENURE: TENURE}


def select_model_inputs(frame: pd.DataFrame, extra: tuple[str, ...] = ()) -> pd.DataFrame:
    """Keep the model's features. "No internet service" becomes "No": internet_service says it."""
    chosen = frame[[*MODEL_FEATURES, *extra]]
    merged = chosen.replace({schema.NO_INTERNET: "No", schema.NO_PHONE: "No"})
    # Files mark a missing value as NaN and databases as None. The imputer only knows NaN.
    categories = merged.columns.difference(schema.NUMERIC_FEATURES)
    as_objects = merged[categories].astype(object)
    return merged.assign(**as_objects.where(as_objects.notna(), np.nan))


def build_preprocessor(*, extra: tuple[str, ...] = (), log_tenure: bool = True) -> Pipeline:
    """Everything that learns from data is in here, so it is fitted on training rows only.

    The arguments exist to measure alternatives; the real model uses the defaults.
    """
    extra_numbers = [name for name in extra if name in schema.NUMERIC_FEATURES]
    extra_categories = {
        column.name: list(column.allowed)
        for column in schema.CATEGORICAL_COLUMNS
        if column.name in extra
    }
    # senior_citizen holds Yes/No after cleaning, not the 0/1 of the raw file.
    if "senior_citizen" in extra_categories:
        extra_categories["senior_citizen"] = list(schema.YES_NO)
    allowed = MODEL_CATEGORIES | extra_categories

    categories = make_pipeline(
        SimpleImputer(strategy="most_frequent"),
        OneHotEncoder(categories=list(allowed.values()), sparse_output=False),
    )
    # The first months matter most: the log spreads them out and squeezes later ones together.
    reshape = FunctionTransformer(np.log1p if log_tenure else None, feature_names_out="one-to-one")
    tenure = make_pipeline(SimpleImputer(strategy="median"), reshape, StandardScaler())
    steps = [("categories", categories, list(allowed)), ("tenure", tenure, [TENURE])]
    if extra_numbers:
        numbers = make_pipeline(SimpleImputer(strategy="median"), StandardScaler())
        steps.append(("numbers", numbers, extra_numbers))

    encode = ColumnTransformer(steps, verbose_feature_names_out=False)
    return Pipeline(
        [
            ("select", FunctionTransformer(select_model_inputs, kw_args={"extra": extra})),
            ("encode", encode.set_output(transform="pandas")),
        ]
    )
