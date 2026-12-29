"""Download the public Telco dataset and prepare it for modelling."""

import hashlib
import io
import json
import logging
import urllib.request
import zipfile
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from app.core.config import Settings
from app.ml import schema
from app.ml.cleaning import clean
from app.ml.ingestion import DataIngestionError, raise_on_errors, read_customer_csv, validate
from app.ml.splitting import split_train_test

logger = logging.getLogger(__name__)

DATASET_URL = "https://www.kaggle.com/api/v1/datasets/download/blastchar/telco-customer-churn"
ARCHIVE_MEMBER = "WA_Fn-UseC_-Telco-Customer-Churn.csv"
CSV_SHA256 = "88be4b93fbe0cc83421af1c503794c97c342eca914c1576db7c276e61d61358a"


def download_dataset(destination: Path) -> None:
    """Fetch the CSV, unless it is already there. Its fingerprint must match the known file."""
    if destination.is_file():
        verify_checksum(destination.read_bytes())
        logger.info("Dataset already present: %s", destination)
        return

    with urllib.request.urlopen(DATASET_URL, timeout=60) as response:
        archive = zipfile.ZipFile(io.BytesIO(response.read()))
    content = archive.read(ARCHIVE_MEMBER)
    verify_checksum(content)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)
    logger.info("Downloaded dataset to %s", destination)


def verify_checksum(content: bytes) -> None:
    actual = hashlib.sha256(content).hexdigest()
    if actual != CSV_SHA256:
        raise DataIngestionError(
            f"Dataset fingerprint is {actual}, expected {CSV_SHA256}. The file has changed."
        )


def prepare_dataset(settings: Settings) -> dict:
    """Validate, clean and split the raw CSV, then write the results and a quality report."""
    raw = read_customer_csv(settings.raw_csv)
    issues = validate(raw)
    raise_on_errors(issues)
    cleaned, cleaning_report = clean(raw)
    train, test = split_train_test(cleaned, test_size=settings.test_size, seed=settings.random_seed)

    report = {
        "source_file": settings.raw_csv.name,
        "issues": [issue.as_dict() for issue in issues],
        "cleaning": asdict(cleaning_report),
        "split": {
            "seed": settings.random_seed,
            "train": _describe_split(train),
            "test": _describe_split(test),
        },
    }

    output = settings.processed_dir
    output.mkdir(parents=True, exist_ok=True)
    train.to_csv(output / "train.csv", index=False)
    test.to_csv(output / "test.csv", index=False)
    (output / "quality_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    logger.info("Wrote %d training and %d test rows to %s", len(train), len(test), output)
    return report


def _describe_split(frame: pd.DataFrame) -> dict:
    return {"rows": len(frame), "churn_rate": round(float(frame[schema.TARGET].mean()), 4)}
