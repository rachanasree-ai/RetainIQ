"""Reports as CSV files. They use stored scores, so an old period gives the same report again."""

import csv
import io
from collections import defaultdict
from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, selectinload

from app.core.errors import InvalidInputError, NotFoundError
from app.models import Customer, CustomerPrediction, ModelVersion
from app.services.advisor import expected_loss


class ReportKind(StrEnum):
    RISK = "risk"
    REVENUE = "revenue"
    MODEL = "model"


class ReportService:
    def __init__(self, session: Session):
        self._session = session

    def build(self, kind: ReportKind, first: date | None, last: date | None) -> str:
        """Both days are included. Days follow UTC."""
        if first and last and first > last:
            raise InvalidInputError("The first day must not be after the last day")
        period = []
        if first:
            period.append(CustomerPrediction.predicted_at >= _start_of(first))
        if last:
            period.append(CustomerPrediction.predicted_at < _start_of(last + timedelta(days=1)))
        make = {
            ReportKind.RISK: self._risk,
            ReportKind.REVENUE: self._revenue,
            ReportKind.MODEL: self._model,
        }[kind]
        rows = list(make(period))
        if len(rows) == 1:  # only the headings
            raise NotFoundError(self._why_empty(kind))
        output = io.StringIO()
        csv.writer(output, lineterminator="\n").writerows(rows)
        return output.getvalue()

    def _why_empty(self, kind: ReportKind) -> str:
        """An empty file would leave the reader guessing."""
        if kind == ReportKind.MODEL:
            return "There is no model yet"
        first, last = self._session.execute(
            select(
                func.min(CustomerPrediction.predicted_at), func.max(CustomerPrediction.predicted_at)
            )
            .join(Customer, Customer.id == CustomerPrediction.customer_id)
            .where(Customer.deleted_at.is_(None))
        ).one()
        if first is None:
            return "No customer has a score yet. Score the customers first."
        days = _readable(first)
        if _readable(last) != days:
            days = f"days from {days} to {_readable(last)}"
        return f"No customer was scored in this period. Choose {days}, or leave both empty."

    def _newest_scores(self, period: list) -> list[tuple[str, CustomerPrediction]]:
        """The last score of every customer within the period."""
        query = (
            select(Customer.external_id, CustomerPrediction)
            .join(Customer, Customer.id == CustomerPrediction.customer_id)
            .where(Customer.deleted_at.is_(None), *period)
            .ext(distinct_on(CustomerPrediction.customer_id))
            .order_by(
                CustomerPrediction.customer_id,
                CustomerPrediction.predicted_at.desc(),
                CustomerPrediction.id.desc(),
            )
        )
        return [(external_id, score) for external_id, score in self._session.execute(query)]

    def _risk(self, period: list) -> Iterator[list]:
        yield [
            "customer_id",
            "risk",
            "churn_probability",
            "monthly_charges",
            "expected_monthly_loss",
            "contact_advised",
            "scored_at",
            "model_version",
        ]
        for external_id, score in sorted(
            self._newest_scores(period), key=lambda row: (-_loss(row[1]), row[0])
        ):
            yield [
                external_id,
                score.risk_category,
                f"{score.churn_probability:.4f}",
                score.monthly_charges_at_scoring,
                _loss(score),
                "yes" if score.contact_recommended else "no",
                score.predicted_at.isoformat(timespec="seconds"),
                score.model_version.version,
            ]

    def _revenue(self, period: list) -> Iterator[list]:
        yield [
            "group_type",
            "group",
            "customers",
            "monthly_revenue",
            "expected_monthly_loss",
            "high_risk_revenue",
        ]
        groups: dict[tuple[str, str], list[CustomerPrediction]] = defaultdict(list)
        for _, score in self._newest_scores(period):
            groups["all", "all"].append(score)
            groups["risk", score.risk_category].append(score)
            for name in ("contract", "internet_service", "payment_method"):
                groups[name, score.input_features.get(name) or "not known"].append(score)
        for (kind, name), scores in sorted(groups.items()):
            yield [
                kind,
                name,
                len(scores),
                _total(score.monthly_charges_at_scoring for score in scores),
                _total(_loss(score) for score in scores),
                _total(s.monthly_charges_at_scoring for s in scores if s.risk_category == "High"),
            ]

    def _model(self, period: list) -> Iterator[list]:
        yield [
            "model_version",
            "algorithm",
            "trained_at",
            "in_use",
            "scores_made_in_period",
            "measured_on",
            "measure",
            "value",
        ]
        made = dict(
            self._session.execute(
                select(CustomerPrediction.model_version_id, func.count())
                .where(*period)
                .group_by(CustomerPrediction.model_version_id)
            ).all()
        )
        models = self._session.scalars(
            select(ModelVersion)
            .options(selectinload(ModelVersion.metrics))
            .order_by(ModelVersion.trained_at.desc())
        )
        for model in models:
            for metric in model.metrics:
                yield [
                    model.version,
                    model.algorithm,
                    model.trained_at.isoformat(timespec="seconds"),
                    "yes" if model.is_active else "no",
                    made.get(model.id, 0),
                    metric.dataset,
                    metric.metric_name,
                    f"{metric.metric_value:.4f}",
                ]


def _start_of(day: date) -> datetime:
    return datetime.combine(day, time(), UTC)


def _readable(moment: datetime) -> str:
    day = moment.astimezone(UTC)
    return f"{day.day} {day:%b %Y}"


def _loss(score: CustomerPrediction) -> Decimal:
    return expected_loss(score.churn_probability, score.monthly_charges_at_scoring)


def _total(values) -> Decimal:
    return sum(values, Decimal("0.00"))
