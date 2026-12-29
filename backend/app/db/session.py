"""Connect to PostgreSQL. RetainIQ uses Supabase, which is PostgreSQL hosted online."""

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

from app.core.config import Settings

LOCAL_HOSTS = {"localhost", "127.0.0.1"}
PASSWORD_PLACEHOLDER = "[YOUR-PASSWORD]"  # the text Supabase shows


class DatabaseNotConfiguredError(Exception):
    """The connection details in .env are missing or incomplete."""


def build_url(settings: Settings) -> URL:
    """Accept the connection string as Supabase shows it, with the password kept separately.

    A separate password may contain any character. Inside the string, some would need escaping.
    """
    if settings.database_url is None or not settings.database_url.get_secret_value().strip():
        raise DatabaseNotConfiguredError(
            "RETAINIQ_DATABASE_URL is empty in .env. See 'Connect Supabase' in the README."
        )
    try:
        url = make_url(settings.database_url.get_secret_value().strip())
    except ArgumentError:
        # The original error repeats the string, which may contain a password.
        raise DatabaseNotConfiguredError("RETAINIQ_DATABASE_URL is not a valid address") from None

    if settings.database_password and settings.database_password.get_secret_value():
        url = url.set(password=settings.database_password.get_secret_value())
    if url.password == PASSWORD_PLACEHOLDER:
        raise DatabaseNotConfiguredError("Fill in RETAINIQ_DATABASE_PASSWORD in .env")

    url = url.set(drivername="postgresql+psycopg")
    if url.host not in LOCAL_HOSTS and "sslmode" not in url.query:
        url = url.update_query_dict({"sslmode": "require"})
    return url


def build_engine(settings: Settings) -> Engine:
    return create_engine(
        build_url(settings),
        pool_size=5,
        max_overflow=2,
        pool_pre_ping=True,  # replaces connections that the server closed while idle
        hide_parameters=True,  # keeps customer values out of error messages
        connect_args={"connect_timeout": 10, "prepare_threshold": None},
    )
