"""Command line entry point. Run `python -m app.cli --help` for the list of tasks."""

import argparse
import logging
import sys
from pathlib import Path

from sqlalchemy.exc import OperationalError

from app import setup
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import DatabaseNotConfiguredError
from app.ml.dataset import download_dataset, prepare_dataset
from app.ml.eda import run_eda
from app.ml.ingestion import DataIngestionError, DataValidationError
from app.ml.model_workflow import evaluate_on_test, score_file, train_and_save
from app.ml.registry import ModelNotAvailableError

EXPECTED_ERRORS = (
    AppError,
    DatabaseNotConfiguredError,
    DataIngestionError,
    DataValidationError,
    ModelNotAvailableError,
    OSError,
    setup.SetupError,
)

# Data and model steps, in the order they depend on each other. "all" runs every one.
STEPS = {
    "download": ("get the dataset", lambda settings: download_dataset(settings.raw_csv)),
    "prepare": ("validate, clean and split it", prepare_dataset),
    "eda": ("analyse the training customers", run_eda),
    "train": ("compare models and save the chosen one", train_and_save),
    "evaluate": ("test the saved model on unseen customers", evaluate_on_test),
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="RetainIQ tasks")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, (description, _) in STEPS.items():
        commands.add_parser(name, help=description)
    commands.add_parser("all", help="run every step above in order")
    predict = commands.add_parser("predict", help="score the customers in a CSV file")
    predict.add_argument("input", type=Path)
    predict.add_argument("output", type=Path)
    commands.add_parser("init-env", help="create the private .env file")
    commands.add_parser("seed", help="create the tables and load demo customers")
    commands.add_parser("migrate", help="create or update the tables, and nothing else")
    describe = commands.add_parser("describe-api", help="save the API description as JSON")
    describe.add_argument("output", type=Path)
    admin = commands.add_parser("create-admin", help="create an administrator account")
    admin.add_argument("email")
    admin.add_argument("name")
    return parser


def run(options: argparse.Namespace, settings: Settings) -> None:
    match options.command:
        case "predict":
            score_file(settings, options.input, options.output)
        case "init-env":
            setup.create_env_file()
        case "seed":
            setup.seed(settings)
        case "migrate":
            setup.update_tables(settings)
        case "describe-api":
            setup.write_api_description(options.output)
        case "create-admin":
            setup.create_admin(settings, options.email, options.name)
        case selected:
            for name, (_, step) in STEPS.items():
                if selected in (name, "all"):
                    step(settings)


def main(arguments: list[str] | None = None) -> int:
    options = build_parser().parse_args(arguments)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logger = logging.getLogger(__name__)
    try:
        run(options, get_settings())
    except EXPECTED_ERRORS as error:
        logger.error("%s failed: %s", options.command, error)
        return 1
    except OperationalError as error:
        logger.error("%s failed: cannot reach the database. %s", options.command, error.orig)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
