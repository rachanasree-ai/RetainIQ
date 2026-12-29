"""Translate customers between the dataset's format, the database and the model's input."""

import math
import uuid
from collections.abc import Iterable
from decimal import Decimal

import pandas as pd

from app.ml import schema
from app.models import Customer, CustomerStatus, DataSource, Subscription

ADDONS = (
    "online_security",
    "online_backup",
    "device_protection",
    "tech_support",
    "streaming_tv",
    "streaming_movies",
)
SERVICE_OPTIONS = ("phone_service", "multiple_lines", *ADDONS)
_RAW_NAMES = {name: raw for raw, name in schema.RENAME_MAP.items()}


def rows_from_frame(cleaned: pd.DataFrame, source: DataSource) -> tuple[list[dict], list[dict]]:
    """Turn cleaned dataset rows into customer and subscription rows for the database."""
    customers, subscriptions = [], []
    for row in cleaned.to_dict(orient="records"):
        customer_id = uuid.uuid4()
        customers.append(
            {
                "id": customer_id,
                "external_id": row[schema.ID],
                "gender": _known(row["gender"]),
                "is_senior": _to_bool(row["senior_citizen"]),
                "has_partner": _to_bool(row["partner"]),
                "has_dependents": _to_bool(row["dependents"]),
                "status": CustomerStatus.CHURNED
                if row.get(schema.TARGET) == 1
                else CustomerStatus.ACTIVE,
                "data_source": source,
            }
        )
        tenure = _known(row["tenure_months"])
        subscriptions.append(
            {
                "customer_id": customer_id,
                "contract_type": _known(row["contract"]),
                "internet_service": _known(row["internet_service"]),
                "payment_method": _known(row["payment_method"]),
                "paperless_billing": _to_bool(row["paperless_billing"]),
                "service_options": {name: _to_bool(row[name]) for name in SERVICE_OPTIONS},
                "tenure_months": None if tenure is None else int(tenure),
                "monthly_charges": _to_money(row["monthly_charges"]),
                "total_charges": _to_money(row["total_charges"]),
            }
        )
    return customers, subscriptions


def frame_for_model(pairs: Iterable[tuple[Customer, Subscription]]) -> pd.DataFrame:
    """Build the table the model expects. Extra columns are ignored by the model."""
    return pd.DataFrame(
        [
            {
                schema.ID: str(customer.id),
                "partner": _to_text(customer.has_partner),
                "dependents": _to_text(customer.has_dependents),
                "contract": subscription.contract_type,
                "internet_service": subscription.internet_service,
                "payment_method": subscription.payment_method,
                "paperless_billing": _to_text(subscription.paperless_billing),
                "tenure_months": subscription.tenure_months,
                **{n: _to_text(subscription.service_options.get(n)) for n in SERVICE_OPTIONS},
            }
            for customer, subscription in pairs
        ]
    ).astype({"tenure_months": "float64"})


def export_row(customer: Customer, subscription: Subscription) -> dict[str, object]:
    """The dataset's own format, so an exported file can be imported again."""
    options = {name: _to_text(subscription.service_options.get(name)) for name in SERVICE_OPTIONS}
    if subscription.internet_service == "No":
        options |= dict.fromkeys(ADDONS, schema.NO_INTERNET)
    if options["phone_service"] == "No":
        options["multiple_lines"] = schema.NO_PHONE
    senior = {True: "1", False: "0", None: None}[customer.is_senior]
    values = {
        schema.ID: customer.external_id,
        "gender": customer.gender,
        "senior_citizen": senior,
        "partner": _to_text(customer.has_partner),
        "dependents": _to_text(customer.has_dependents),
        "tenure_months": subscription.tenure_months,
        "contract": subscription.contract_type,
        "internet_service": subscription.internet_service,
        "payment_method": subscription.payment_method,
        "paperless_billing": _to_text(subscription.paperless_billing),
        "monthly_charges": subscription.monthly_charges,
        "total_charges": subscription.total_charges,
        schema.TARGET: _to_text(customer.status == CustomerStatus.CHURNED),
        **options,
    }
    return {raw: values[name] for name, raw in _RAW_NAMES.items()}


def _known(value: object) -> object | None:
    return None if pd.isna(value) else value


def _to_bool(value: object) -> bool | None:
    return None if pd.isna(value) else value == "Yes"


def _to_text(value: bool | None) -> str | None:
    return {True: "Yes", False: "No", None: None}[value]


def _to_money(value: float) -> Decimal | None:
    return None if math.isnan(value) else Decimal(str(value)).quantize(Decimal("0.01"))
