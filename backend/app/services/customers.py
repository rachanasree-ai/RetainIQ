import csv
import io
import re
import uuid
from datetime import UTC, datetime
from typing import BinaryIO

import pandas as pd
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, InvalidInputError, NotFoundError
from app.ml import schema
from app.ml.cleaning import clean
from app.ml.ingestion import DataIngestionError, Severity, read_customer_csv, validate
from app.models import (
    Customer,
    DataIngestionJob,
    DataSource,
    JobStatus,
    NotificationKind,
    RoleName,
    Subscription,
    User,
)
from app.repositories.customers import CustomerFilter, CustomerRecord, CustomerRepository
from app.schemas.customers import EXTERNAL_ID_PATTERN, CustomerIn, CustomerUpdate
from app.services import audit
from app.services.customer_mapping import export_row, rows_from_frame
from app.services.notifications import notify, users_with_role


class CustomerService:
    def __init__(self, session: Session):
        self._session = session
        self._customers = CustomerRepository(session)

    def get(self, customer_id: uuid.UUID) -> CustomerRecord:
        record = self._customers.get(customer_id)
        if record is None:
            raise NotFoundError("Customer not found")
        return record

    def create(self, user: User, data: CustomerIn) -> CustomerRecord:
        customer = Customer(
            **data.model_dump(exclude={"subscription"}), data_source=DataSource.MANUAL
        )
        customer.subscriptions = [Subscription(**data.subscription.model_dump())]
        self._session.add(customer)
        try:
            # The database decides, so two people adding the same ID at once cannot both succeed.
            self._session.flush()
        except IntegrityError as error:
            self._session.rollback()
            raise ConflictError(f"Customer {data.external_id} already exists") from error
        audit.record(self._session, user.id, "create", "customer", customer.id)
        self._session.commit()
        return self.get(customer.id)

    def update(self, user: User, customer_id: uuid.UUID, data: CustomerUpdate) -> CustomerRecord:
        customer, current, _ = self.get(customer_id)
        changes = data.model_dump(exclude_unset=True, exclude={"subscription"})
        for field, value in changes.items():
            setattr(customer, field, value)
        if data.subscription is not None:
            current.is_current = False
            self._session.flush()  # first, because only one subscription may be current
            self._session.add(
                Subscription(customer_id=customer.id, **data.subscription.model_dump())
            )
            changes["subscription"] = data.subscription.model_dump(mode="json")
        audit.record(self._session, user.id, "update", "customer", customer.id, changes)
        self._session.commit()
        return self.get(customer_id)

    def delete(self, user: User, customer_id: uuid.UUID) -> None:
        """Hide the customer but keep the row, so history and reports stay correct."""
        customer = self.get(customer_id).customer
        customer.deleted_at = datetime.now(UTC)
        audit.record(self._session, user.id, "delete", "customer", customer.id)
        self._session.commit()

    def export(self, filters: CustomerFilter) -> str:
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=list(schema.RENAME_MAP), lineterminator="\n")
        writer.writeheader()
        for record in self._customers.matching(filters):
            writer.writerow(export_row(record.customer, record.subscription))
        return output.getvalue()

    def add_new(self, cleaned: pd.DataFrame, source: DataSource) -> tuple[int, int]:
        """Add customers whose ID is new. Returns how many were added and how many skipped."""
        known = cleaned[schema.ID].isin(self._customers.existing_external_ids())
        self._customers.add_many(*rows_from_frame(cleaned[~known], source))
        return int((~known).sum()), int(known.sum())

    def import_csv(self, user: User, file_name: str, content: BinaryIO) -> DataIngestionJob:
        """Import a whole file or nothing. A failed attempt is recorded with every problem."""
        job = DataIngestionJob(
            started_by=user.id, file_name=file_name[:255], status=JobStatus.FAILED, issues=[]
        )
        self._session.add(job)
        try:
            raw = read_customer_csv(content)
            issues = [issue.as_dict() for issue in validate(raw, require_target=False)]
            if not any(issue["rule"] in ("missing_column", "no_rows") for issue in issues):
                issues += _check_for_storage(raw)
        except DataIngestionError as error:
            issues = [{"severity": "error", "rule": "unreadable_file", "message": str(error)}]
        job.issues = issues

        errors = [issue for issue in issues if issue["severity"] == Severity.ERROR]
        if not errors:
            job.rows_added, job.rows_skipped = self.add_new(clean(raw)[0], DataSource.IMPORT)
            job.status = JobStatus.COMPLETED
        self._session.flush()
        summary = {"added": job.rows_added, "skipped": job.rows_skipped, "errors": len(errors)}
        audit.record(self._session, user.id, "import", "ingestion_job", job.id, summary)
        if errors:
            notify(
                self._session,
                [user.id, *users_with_role(self._session, RoleName.ADMIN)],
                NotificationKind.FAILED_IMPORT,
                f"The import of {job.file_name[:200]} failed. Nothing was added.",
                "/customers/import",
            )
        self._session.commit()
        if errors:
            details = {"job_id": str(job.id), "issues": issues}
            raise InvalidInputError("The file has problems. Nothing was imported.", details)
        return job


def _check_for_storage(raw: pd.DataFrame) -> list[dict]:
    """Rules that matter for saving customers but not for training a model."""
    ids = raw[schema.ID_RAW].dropna()
    bad_ids = int((~ids.map(lambda value: bool(re.match(EXTERNAL_ID_PATTERN, value)))).sum())
    no_price = int(raw["MonthlyCharges"].isna().sum())
    found = [
        (bad_ids, "invalid_id", schema.ID_RAW, "may only use letters, digits, - and _"),
        (no_price, "missing_price", "MonthlyCharges", "need a monthly charge"),
    ]
    return [
        {
            "severity": Severity.ERROR.value,
            "rule": rule,
            "column": column,
            "row_count": count,
            "message": f"{column}: {count} row(s) {text}",
        }
        for count, rule, column, text in found
        if count
    ]
