import uuid

from sqlalchemy import insert, select, text
from sqlalchemy.orm import Session

from app.models import SCHEMA, Customer, CustomerPrediction


class PredictionRepository:
    def __init__(self, session: Session):
        self._session = session

    def add_many(self, rows: list[dict]) -> None:
        if rows:
            self._session.execute(insert(CustomerPrediction), rows)

    def refresh_statistics(self) -> None:
        """Tell PostgreSQL about many new rows. Until it knows, it can choose very slow plans."""
        self._session.execute(text(f"ANALYZE {SCHEMA}.customer_predictions"))

    def get(self, prediction_id: int) -> CustomerPrediction | None:
        """Predictions of deleted customers are not shown."""
        query = (
            select(CustomerPrediction)
            .join(Customer)
            .where(CustomerPrediction.id == prediction_id, Customer.deleted_at.is_(None))
        )
        return self._session.scalar(query)

    def history(self, customer_id: uuid.UUID, limit: int) -> list[CustomerPrediction]:
        """Newest first."""
        query = (
            select(CustomerPrediction)
            .where(CustomerPrediction.customer_id == customer_id)
            .order_by(CustomerPrediction.predicted_at.desc(), CustomerPrediction.id.desc())
            .limit(limit)
        )
        return list(self._session.scalars(query))
