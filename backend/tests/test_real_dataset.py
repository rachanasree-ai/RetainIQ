"""Checks against the real file. Skipped where it has not been downloaded, such as in CI."""

import pytest

from app.core.config import Settings
from app.ml.cleaning import clean
from app.ml.dataset import prepare_dataset
from app.ml.eda import run_eda
from app.ml.ingestion import read_customer_csv, validate

REAL_CSV = Settings(_env_file=None).raw_csv
pytestmark = pytest.mark.skipif(not REAL_CSV.is_file(), reason="Telco dataset not downloaded")


def test_known_facts_about_the_real_file():
    raw = read_customer_csv(REAL_CSV)
    issues = validate(raw)
    assert [(i.rule, i.column, i.row_count) for i in issues] == [
        ("missing_value", "TotalCharges", 11)
    ]
    cleaned, report = clean(raw)
    assert len(cleaned) == 7043
    assert int(cleaned["churn"].sum()) == 1869
    assert report.new_customer_total_charges_set_to_zero == 11
    assert report.missing_values_remaining == {}


def test_full_run_from_raw_file_to_report(tmp_path):
    settings = Settings(data_dir=tmp_path / "data", eda_dir=tmp_path / "eda", _env_file=None)
    settings.raw_csv.parent.mkdir(parents=True)
    settings.raw_csv.write_bytes(REAL_CSV.read_bytes())

    report = prepare_dataset(settings)
    run_eda(settings)

    assert report["split"]["train"]["rows"] + report["split"]["test"]["rows"] == 7043
    text = (settings.eda_dir / "EDA_RESULTS.md").read_text(encoding="utf-8")
    images = {path.name for path in (settings.eda_dir / "images").iterdir()}
    assert images == {part.split(")")[0] for part in text.split("(images/")[1:]}
