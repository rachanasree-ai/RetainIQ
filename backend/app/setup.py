"""One-time setup tasks for the web application."""

import getpass
import json
import logging
import secrets
from pathlib import Path

import pandas as pd
from alembic import command
from alembic.config import Config
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import PROJECT_ROOT, Settings
from app.db.session import build_engine
from app.main import create_app
from app.models import DataSource, RoleName
from app.schemas.auth import RegisterRequest
from app.services import models as model_service
from app.services.auth import AuthService
from app.services.customers import CustomerService
from app.services.model_provider import ModelProvider
from app.services.predictions import PredictionService

logger = logging.getLogger(__name__)


class SetupError(Exception):
    """Setup cannot continue. The message says what to do."""


def create_env_file(folder: Path = PROJECT_ROOT) -> None:
    """Copy .env.example to .env with a random signing secret. Never replaces an existing file."""
    target = folder / ".env"
    if target.exists():
        raise SetupError(".env already exists, so it was left unchanged")
    template = (folder / ".env.example").read_text(encoding="utf-8")
    line = "RETAINIQ_JWT_SECRET="
    text = template.replace(f"{line}\n", f"{line}{secrets.token_urlsafe(48)}\n")
    target.write_text(text, encoding="utf-8", newline="\n")
    logger.info("Created %s. Now add your Supabase details to it.", target)


def write_api_description(output: Path) -> None:
    """Save the API description that the web interface generates its data types from."""
    unused = Settings(database_url="postgresql://unused@localhost/unused", jwt_secret="-" * 32)
    text = json.dumps(create_app(unused).openapi(), indent=2)
    output.write_text(text + "\n", encoding="utf-8", newline="\n")


def migrate(engine) -> None:
    """Create or update the tables."""
    config = Config(PROJECT_ROOT / "backend" / "alembic.ini")
    config.attributes["engine"] = engine
    command.upgrade(config, "head")


def update_tables(settings: Settings) -> None:
    """Bring an existing database up to date. The data in it stays."""
    engine = build_engine(settings)
    migrate(engine)
    engine.dispose()
    logger.info("The tables are up to date")


def seed(settings: Settings) -> None:
    """Create the tables, register the newest model, load demo customers and score them.

    The demo customers are the test customers: the model has never seen them, so the
    probabilities on screen are honest. Running this again adds nothing twice.
    """
    engine = build_engine(settings)
    migrate(engine)
    with Session(engine, expire_on_commit=False) as session:
        model = model_service.register_latest(session, settings)
        logger.info("Active model: %s", model.version)
        demo = pd.read_csv(settings.processed_dir / "test.csv")
        added, skipped = CustomerService(session).add_new(demo, DataSource.DEMO)
        session.commit()
        logger.info("Customers: %d added, %d already there", added, skipped)
        if added:
            run = PredictionService(session, ModelProvider(settings)).score_all(None)
            logger.info("Scored %d active customers: %s", run.scored, run.risk_counts)
    engine.dispose()


def create_admin(settings: Settings, email: str, name: str) -> None:
    """Ask for the password on screen, so it never appears in the command history."""
    password = getpass.getpass("Password for the new administrator: ")
    if password != getpass.getpass("Repeat it: "):
        raise SetupError("The passwords are different")
    try:
        account = RegisterRequest(email=email, password=password, full_name=name)
    except ValidationError as error:
        problems = "; ".join(f"{item['loc'][0]}: {item['msg']}" for item in error.errors())
        raise SetupError(problems) from None  # the original would show the password
    engine = build_engine(settings)
    with Session(engine) as session:
        AuthService(session, settings).register(
            account.email, password, account.full_name, RoleName.ADMIN
        )
    engine.dispose()
    logger.info("Created administrator %s", account.email)
