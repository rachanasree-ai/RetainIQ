import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status

from app.api.deps import (
    AdminOrAnalyst,
    CurrentUser,
    PageNumber,
    PageSize,
    SessionDep,
    SettingsDep,
)
from app.core.errors import FileTooLargeError, InvalidInputError, NotFoundError
from app.ml.risk import RiskCategory
from app.models import CustomerStatus, DataIngestionJob
from app.repositories.customers import CustomerFilter, CustomerRecord, CustomerRepository
from app.schemas.common import Page
from app.schemas.customers import (
    Contract,
    CustomerIn,
    CustomerOut,
    CustomerUpdate,
    IngestionJobOut,
    InternetService,
)
from app.services.customers import CustomerService

router = APIRouter(tags=["Customers"])
Sort = Literal[
    "external_id",
    "-external_id",
    "created_at",
    "-created_at",
    "monthly_charges",
    "-monthly_charges",
    "tenure_months",
    "-tenure_months",
    "churn_probability",
    "-churn_probability",
]


def read_filters(
    search: Annotated[str | None, Query(max_length=50)] = None,
    status: CustomerStatus | None = None,
    risk: RiskCategory | None = None,
    contract: Contract | None = None,
    plan: InternetService | None = None,
    segment_id: Annotated[int | None, Query(ge=1)] = None,
) -> CustomerFilter:
    return CustomerFilter(
        search=search,
        status=status,
        risk=risk,
        contract=contract,
        plan=plan,
        segment_id=segment_id,
    )


Filters = Annotated[CustomerFilter, Depends(read_filters)]


def to_response(record: CustomerRecord) -> CustomerOut:
    details = {name: getattr(record.customer, name) for name in _CUSTOMER_FIELDS}
    return CustomerOut.model_validate(
        details | {"subscription": record.subscription, "latest_prediction": record.prediction},
        from_attributes=True,
    )


_CUSTOMER_FIELDS = CustomerOut.model_fields.keys() - {"subscription", "latest_prediction"}


@router.get("/customers")
def list_customers(
    _: CurrentUser,
    session: SessionDep,
    filters: Filters,
    sort: Sort = "external_id",
    page: PageNumber = 1,
    page_size: PageSize = 25,
) -> Page[CustomerOut]:
    records, total = CustomerRepository(session).page(
        filters, sort=sort, page=page, page_size=page_size
    )
    items = [to_response(record) for record in records]
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.post("/customers", status_code=status.HTTP_201_CREATED)
def create_customer(body: CustomerIn, user: CurrentUser, session: SessionDep) -> CustomerOut:
    return to_response(CustomerService(session).create(user, body))


@router.get("/customers/export", response_class=Response)
def export_customers(_: CurrentUser, session: SessionDep, filters: Filters) -> Response:
    """Download the matching customers as CSV, in the format that the import accepts."""
    return Response(
        CustomerService(session).export(filters),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="customers.csv"'},
    )


@router.get("/customers/{customer_id}")
def get_customer(customer_id: uuid.UUID, _: CurrentUser, session: SessionDep) -> CustomerOut:
    return to_response(CustomerService(session).get(customer_id))


@router.patch("/customers/{customer_id}")
def update_customer(
    customer_id: uuid.UUID, body: CustomerUpdate, user: CurrentUser, session: SessionDep
) -> CustomerOut:
    return to_response(CustomerService(session).update(user, customer_id, body))


@router.delete("/customers/{customer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_customer(customer_id: uuid.UUID, user: AdminOrAnalyst, session: SessionDep) -> None:
    CustomerService(session).delete(user, customer_id)


@router.post("/ingestion/jobs", status_code=status.HTTP_201_CREATED)
def import_customers(
    file: Annotated[UploadFile, File(description="CSV in the Telco dataset format")],
    user: AdminOrAnalyst,
    session: SessionDep,
    settings: SettingsDep,
) -> IngestionJobOut:
    """Add the customers in a CSV. IDs that already exist are skipped, never overwritten."""
    name = file.filename or ""
    if not name.lower().endswith(".csv"):
        raise InvalidInputError("Upload a .csv file")
    if (file.size or 0) > settings.max_upload_mb * 1024 * 1024:
        raise FileTooLargeError(f"The file is larger than {settings.max_upload_mb} MB")
    return IngestionJobOut.model_validate(
        CustomerService(session).import_csv(user, name, file.file)
    )


@router.get("/ingestion/jobs/{job_id}")
def get_import(job_id: uuid.UUID, _: AdminOrAnalyst, session: SessionDep) -> IngestionJobOut:
    job = session.get(DataIngestionJob, job_id)
    if job is None:
        raise NotFoundError("Import not found")
    return IngestionJobOut.model_validate(job)
