"""Train, evaluate and score on invented customers, from files to reports."""

import json

import pandas as pd
import pytest

from app import cli
from app.ml import model_workflow
from app.ml.predictor import ChurnPredictor
from app.ml.registry import MODEL_FILE, ModelNotAvailableError, load_model


def test_training_saves_a_model_with_its_history(ml_settings, saved_model):
    loaded = load_model(ml_settings.models_dir)
    assert loaded.metadata == json.loads(json.dumps(saved_model.metadata))
    assert loaded.metadata["training_rows"] == 320
    assert 0 < loaded.metadata["threshold"] < 1
    report = (ml_settings.model_report_dir / "TRAINING_RESULTS.md").read_text(encoding="utf-8")
    for image in report.split("(images/")[1:]:
        assert (ml_settings.model_report_dir / "images" / image.split(")")[0]).is_file()


def test_evaluation_uses_the_unseen_customers(ml_settings, saved_model):
    results = model_workflow.evaluate_on_test(ml_settings)
    assert results["rows"] == 80
    assert results["metrics"]["roc_auc"] > 0.6
    assert sum(row["customers"] for row in results["risk_categories"].values()) == 80
    assert (ml_settings.model_report_dir / "TEST_RESULTS.md").is_file()


def test_a_file_without_outcomes_can_be_scored(ml_settings, saved_model, raw_customers, tmp_path):
    source, output = tmp_path / "new.csv", tmp_path / "scores.csv"
    new = raw_customers.drop(columns="Churn").head(20)
    new.loc[0, "Contract"] = None  # a gap in the file must not stop the others being scored
    new.to_csv(source, index=False)
    model_workflow.score_file(ml_settings, source, output)
    scores = pd.read_csv(output)
    assert set(scores["customer_id"]) == set(raw_customers["customerID"].head(20))
    assert scores["churn_probability"].is_monotonic_decreasing
    assert scores["model_version"].unique().tolist() == [saved_model.metadata["version"]]
    assert scores["main_factors"].str.contains("risk").all()


def test_one_customer_scores_the_same_alone_as_in_a_batch(ml_settings, saved_model, customers):
    predictor = ChurnPredictor.load(ml_settings)
    batch = predictor.predict(customers)["churn_probability"]
    alone = predictor.predict(customers.iloc[[7]])["churn_probability"]
    assert alone[0] == pytest.approx(batch[7])
    factors = predictor.explain(customers.iloc[[7]])[0]
    assert len(factors) == 3
    assert abs(factors[0].contribution) >= abs(factors[1].contribution)


def test_changed_or_missing_models_are_refused(ml_settings, saved_model, tmp_path):
    with pytest.raises(ModelNotAvailableError, match="train"):
        load_model(tmp_path)
    with pytest.raises(ModelNotAvailableError, match="version nope"):
        load_model(ml_settings.models_dir, "nope")

    copy = tmp_path / "changed"
    copy.mkdir()
    for file in saved_model.folder.iterdir():
        (copy / file.name).write_bytes(file.read_bytes())
    (copy / MODEL_FILE).write_bytes(b"something else")
    with pytest.raises(ModelNotAvailableError, match="does not match"):
        load_model(tmp_path)


def test_command_line_reports_problems_with_an_exit_code(
    ml_settings, saved_model, tmp_path, monkeypatch
):
    monkeypatch.setattr(cli, "get_settings", lambda: ml_settings)
    output = str(tmp_path / "out.csv")
    assert cli.main(["predict", str(tmp_path / "missing.csv"), output]) == 1
    assert cli.main(["predict", str(ml_settings.raw_csv), output]) == 0
