from collections import Counter

import numpy as np
import pandas as pd
from sqlalchemy import delete, insert, select, text
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.core.errors import ConflictError
from app.ml.segmentation import SegmentationError, find_groups
from app.models import CustomerSegment, SegmentMember, SegmentRun, User
from app.repositories.customers import CustomerRecord, CustomerRepository
from app.services import audit
from app.services.advisor import expected_loss

ONE_AT_A_TIME = 7301  # any fixed number: PostgreSQL uses it as the name of a lock


class SegmentService:
    def __init__(self, session: Session, settings: Settings):
        self._session = session
        self._settings = settings

    def latest(self) -> SegmentRun | None:
        query = (
            select(SegmentRun)
            .options(selectinload(SegmentRun.segments))
            .order_by(SegmentRun.id.desc())
            .limit(1)
        )
        return self._session.scalar(query)

    def run(self, user: User) -> SegmentRun:
        """Make the segments again from today's customers. The old ones are replaced."""
        self._session.execute(text(f"SELECT pg_advisory_xact_lock({ONE_AT_A_TIME})"))
        records = CustomerRepository(self._session).active()
        table = pd.DataFrame(
            [(r.subscription.tenure_months, r.subscription.monthly_charges) for r in records],
            columns=["tenure_months", "monthly_charges"],
        )
        try:
            groups = find_groups(table, self._settings.random_seed)
        except SegmentationError as error:
            raise ConflictError(str(error)) from error

        self._session.execute(delete(SegmentRun))
        run = SegmentRun(
            created_by=user.id,
            customers=len(records),
            quality={"separation": groups.separation, "stability": groups.stability},
        )
        run.segments = [
            CustomerSegment(name=name, profile=_profile([records[i] for i in members]))
            for name, members in _members(groups.names, groups.labels)
        ]
        self._session.add(run)
        self._session.flush()
        self._session.execute(
            insert(SegmentMember),
            [
                {"customer_id": records[i].customer.id, "segment_id": segment.id}
                for segment, (_, members) in zip(
                    run.segments, _members(groups.names, groups.labels), strict=True
                )
                for i in members
            ],
        )
        audit.record(
            self._session, user.id, "create", "segments", run.id, {"segments": len(groups.names)}
        )
        self._session.commit()
        return run


def _members(names: list[str], labels: np.ndarray) -> list[tuple[str, np.ndarray]]:
    return [(name, np.flatnonzero(labels == number)) for number, name in enumerate(names)]


def _profile(records: list[CustomerRecord]) -> dict:
    """What the group looks like. Money is stored as text, which keeps every cent."""
    plans = [record.subscription for record in records]
    scores = [record.prediction for record in records if record.prediction]
    tenures = [plan.tenure_months for plan in plans if plan.tenure_months is not None]
    losses = [
        expected_loss(record.prediction.churn_probability, record.subscription.monthly_charges)
        for record in records
        if record.prediction
    ]
    revenue = sum(plan.monthly_charges for plan in plans)
    return {
        "customers": len(records),
        "average_tenure_months": round(float(np.mean(tenures)), 1) if tenures else None,
        "average_monthly_charges": str(round(revenue / len(plans), 2)),
        "monthly_revenue": str(revenue),
        "average_churn_probability": (
            round(float(np.mean([score.churn_probability for score in scores])), 4)
            if scores
            else None
        ),
        "high_risk_customers": sum(score.risk_category == "High" for score in scores),
        "expected_monthly_loss": str(sum(losses)) if losses else None,
        "most_common_contract": _most_common(plan.contract_type for plan in plans),
        "most_common_internet": _most_common(plan.internet_service for plan in plans),
    }


def _most_common(values) -> dict | None:
    counts = Counter(value for value in values if value is not None)
    if not counts:
        return None
    value, count = counts.most_common(1)[0]
    return {"value": value, "share": round(count / counts.total(), 4)}
