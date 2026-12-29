"""What all tables share."""

from datetime import datetime
from typing import ClassVar

from sqlalchemy import DateTime, MetaData, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Supabase publishes the "public" schema through its own web API. A separate schema keeps
# RetainIQ's tables reachable only through our backend, where permissions are checked.
SCHEMA = "retainiq"

# Fixed naming rules, so that migrations can refer to every constraint by name.
NAMING = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(schema=SCHEMA, naming_convention=NAMING)
    type_annotation_map: ClassVar = {datetime: DateTime(timezone=True)}


class Timestamps:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


def one_of(column: str, values: list[str]) -> str:
    """SQL for "this column holds one of these values". Only used with our own constants."""
    return f"{column} IN ({', '.join(f"'{value}'" for value in values)})"
