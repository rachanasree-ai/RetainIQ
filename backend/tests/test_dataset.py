import json

import pandas as pd
import pytest

from app.core.config import Settings
from app.ml.dataset import prepare_dataset, verify_checksum
from app.ml.ingestion import DataIngestionError, DataValidationError
from app.ml.splitting import split_train_test


@pytest.fixture
def settings(tmp_path):
    (tmp_path / "raw").mkdir()
    return Settings(data_dir=tmp_path, random_seed=42, test_size=0.2, _env_file=None)


@pytest.fixture
def small_file(make_raw):
    """100 customers, 30 of whom churned."""
    return make_raw(*({"Churn": "Yes" if number < 30 else "No"} for number in range(100)))


def test_prepare_writes_disjoint_stratified_splits(settings, small_file):
    small_file.to_csv(settings.raw_csv, index=False)
    report = prepare_dataset(settings)

    train = pd.read_csv(settings.processed_dir / "train.csv")
    test = pd.read_csv(settings.processed_dir / "test.csv")
    assert (len(train), len(test)) == (80, 20)
    assert set(train["customer_id"]).isdisjoint(test["customer_id"])
    assert set(train["customer_id"]) | set(test["customer_id"]) == set(small_file["customerID"])
    assert train["churn"].mean() == test["churn"].mean() == pytest.approx(0.3)

    saved = json.loads((settings.processed_dir / "quality_report.json").read_text())
    assert saved == report


def test_prepare_writes_nothing_when_the_file_is_invalid(settings, small_file):
    small_file.loc[0, "Contract"] = "Weekly"
    small_file.to_csv(settings.raw_csv, index=False)
    with pytest.raises(DataValidationError, match="Contract"):
        prepare_dataset(settings)
    assert not settings.processed_dir.exists()


def test_split_is_reproducible_and_depends_on_the_seed():
    frame = pd.DataFrame({"customer_id": range(100), "churn": [0, 1] * 50})
    first, _ = split_train_test(frame, test_size=0.2, seed=1)
    again, _ = split_train_test(frame, test_size=0.2, seed=1)
    other, _ = split_train_test(frame, test_size=0.2, seed=2)
    assert list(first["customer_id"]) == list(again["customer_id"])
    assert list(first["customer_id"]) != list(other["customer_id"])


def test_changed_dataset_is_rejected():
    with pytest.raises(DataIngestionError, match="fingerprint"):
        verify_checksum(b"not the dataset")
