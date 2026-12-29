"""First-time setup: tables, .env file, demo data and the first administrator."""

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import cli, setup
from app.core.config import PROJECT_ROOT, Settings
from app.core.security import verify_password
from app.db.session import build_engine
from app.models import Customer, CustomerPrediction, ModelVersion, RoleName
from app.repositories.users import UserRepository


@pytest.fixture
def empty_database(database_url, api_settings, saved_model, monkeypatch):
    """A separate database, because these commands save for real."""
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute("DROP DATABASE IF EXISTS setup_test")
        connection.execute("CREATE DATABASE setup_test")
    url = SecretStr(database_url.rsplit("/", 1)[0] + "/setup_test")
    settings = api_settings.model_copy(update={"database_url": url})
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    return settings


def test_migrations_match_the_models(engine):
    config = Config(PROJECT_ROOT / "backend" / "alembic.ini")
    config.attributes["engine"] = engine
    command.check(config)  # raises when a model changed without a migration


def test_migrate_updates_the_tables_and_keeps_the_data(empty_database):
    assert cli.main(["seed"]) == 0
    assert cli.main(["migrate"]) == 0
    engine = build_engine(empty_database)
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(Customer)) == 80
    engine.dispose()


def test_seed_loads_unseen_customers_once(empty_database):
    assert cli.main(["seed"]) == 0
    assert cli.main(["seed"]) == 0
    engine = build_engine(empty_database)
    with Session(engine) as session:
        count = {
            table: session.scalar(select(func.count()).select_from(table))
            for table in (Customer, CustomerPrediction, ModelVersion)
        }
        active = select(func.count()).select_from(Customer).where(Customer.status == "active")
        assert count[Customer] == 80  # the test split only
        assert count[CustomerPrediction] == session.scalar(active) > 0
        assert count[ModelVersion] == 1
    engine.dispose()


def test_create_admin(empty_database, monkeypatch):
    engine = build_engine(empty_database)
    setup.migrate(engine)

    def create(*typed):
        answers = iter(typed)
        monkeypatch.setattr(setup.getpass, "getpass", lambda _: next(answers))
        return cli.main(["create-admin", "Boss@Example.com", "Boss"])

    assert create("a long test phrase", "something else") == 1
    assert create("short", "short") == 1
    assert create("a long test phrase", "a long test phrase") == 0
    assert create("a long test phrase", "a long test phrase") == 1  # already exists
    with Session(engine) as session:
        user = UserRepository(session).by_email("boss@example.com")
        assert user.role_name == RoleName.ADMIN
        assert verify_password("a long test phrase", user.password_hash)
    engine.dispose()


def test_env_file_gets_its_own_secret_and_is_never_replaced(tmp_path):
    example = (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8")
    (tmp_path / ".env.example").write_text(example, encoding="utf-8")
    setup.create_env_file(tmp_path)
    settings = Settings(_env_file=tmp_path / ".env")
    assert len(settings.jwt_secret.get_secret_value()) >= 32
    assert settings.database_url is None  # left for the user to fill in
    with pytest.raises(setup.SetupError, match="already exists"):
        setup.create_env_file(tmp_path)


def test_commands_explain_a_missing_or_unreachable_database(monkeypatch, caplog):
    for url, expected in [
        (None, "RETAINIQ_DATABASE_URL is empty"),
        ("postgresql://u:hidden-word@127.0.0.1:1/x", "cannot reach the database"),
    ]:
        settings = Settings(database_url=url, _env_file=None)
        monkeypatch.setattr(cli, "get_settings", lambda settings=settings: settings)
        assert cli.main(["seed"]) == 1
        assert expected in caplog.text
    assert "hidden-word" not in caplog.text
