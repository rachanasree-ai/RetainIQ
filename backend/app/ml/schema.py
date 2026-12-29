"""The data contract: which columns the Telco CSV must have and what they may contain.

Validation, cleaning, EDA and (later) the model pipeline all read this one definition,
so a rule can never be changed in one place and forgotten in another.
"""

from dataclasses import dataclass

NO_INTERNET = "No internet service"
NO_PHONE = "No phone service"
YES_NO = ("No", "Yes")


@dataclass(frozen=True)
class CategoricalColumn:
    raw_name: str
    name: str
    allowed: tuple[str, ...]


@dataclass(frozen=True)
class NumericColumn:
    raw_name: str
    name: str
    minimum: float
    maximum: float
    whole_number: bool = False


ID_RAW, ID = "customerID", "customer_id"
TARGET_RAW, TARGET = "Churn", "churn"

INTERNET_ADDONS_RAW = (
    "OnlineSecurity",
    "OnlineBackup",
    "DeviceProtection",
    "TechSupport",
    "StreamingTV",
    "StreamingMovies",
)
_ADDON_VALUES = (*YES_NO, NO_INTERNET)

CATEGORICAL_COLUMNS = (
    CategoricalColumn("gender", "gender", ("Female", "Male")),
    CategoricalColumn("SeniorCitizen", "senior_citizen", ("0", "1")),
    CategoricalColumn("Partner", "partner", YES_NO),
    CategoricalColumn("Dependents", "dependents", YES_NO),
    CategoricalColumn("PhoneService", "phone_service", YES_NO),
    CategoricalColumn("MultipleLines", "multiple_lines", (*YES_NO, NO_PHONE)),
    CategoricalColumn("InternetService", "internet_service", ("DSL", "Fiber optic", "No")),
    CategoricalColumn("OnlineSecurity", "online_security", _ADDON_VALUES),
    CategoricalColumn("OnlineBackup", "online_backup", _ADDON_VALUES),
    CategoricalColumn("DeviceProtection", "device_protection", _ADDON_VALUES),
    CategoricalColumn("TechSupport", "tech_support", _ADDON_VALUES),
    CategoricalColumn("StreamingTV", "streaming_tv", _ADDON_VALUES),
    CategoricalColumn("StreamingMovies", "streaming_movies", _ADDON_VALUES),
    CategoricalColumn("Contract", "contract", ("Month-to-month", "One year", "Two year")),
    CategoricalColumn("PaperlessBilling", "paperless_billing", YES_NO),
    CategoricalColumn(
        "PaymentMethod",
        "payment_method",
        (
            "Bank transfer (automatic)",
            "Credit card (automatic)",
            "Electronic check",
            "Mailed check",
        ),
    ),
)

# Upper bounds are sanity limits that catch unit mistakes (cents, days), not observed maxima.
NUMERIC_COLUMNS = (
    NumericColumn("tenure", "tenure_months", 0, 600, whole_number=True),
    NumericColumn("MonthlyCharges", "monthly_charges", 0, 10_000),
    NumericColumn("TotalCharges", "total_charges", 0, 1_000_000),
)

CATEGORICAL_FEATURES = [column.name for column in CATEGORICAL_COLUMNS]
NUMERIC_FEATURES = [column.name for column in NUMERIC_COLUMNS]

FEATURES_RAW = [c.raw_name for c in (*CATEGORICAL_COLUMNS, *NUMERIC_COLUMNS)]
RENAME_MAP = {
    ID_RAW: ID,
    TARGET_RAW: TARGET,
    **{c.raw_name: c.name for c in (*CATEGORICAL_COLUMNS, *NUMERIC_COLUMNS)},
}
