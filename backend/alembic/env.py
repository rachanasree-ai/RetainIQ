"""Apply migrations to the database named in .env, or to the engine a test passes in."""

from alembic import context
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import build_engine
from app.models import SCHEMA, Base


def only_our_schema(name, type_, parent_names) -> bool:
    """Supabase has many schemas of its own. Never compare or change those."""
    return name == SCHEMA if type_ == "schema" else True


engine = context.config.attributes.get("engine") or build_engine(get_settings())
with engine.connect() as connection:
    connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}"))
    connection.commit()
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        version_table_schema=SCHEMA,
        include_schemas=True,
        include_name=only_our_schema,
    )
    with context.begin_transaction():
        context.run_migrations()
