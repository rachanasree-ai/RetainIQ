"""Make trained models known to the application and choose which one is used."""

import json
import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import NotFoundError
from app.ml.model_workflow import TEST_RESULTS_FILE
from app.ml.registry import load_model
from app.models import ModelMetric, ModelVersion
from app.services import audit

METRICS = ("pr_auc", "roc_auc", "brier", "accuracy", "precision", "recall", "f1")


def register_latest(session: Session, settings: Settings) -> ModelVersion:
    """Record the newest trained model, with its measured results, and make it active."""
    saved = load_model(settings.models_dir)
    details = saved.metadata
    known = session.scalar(select(ModelVersion).where(ModelVersion.version == details["version"]))
    if known is not None:
        return activate(session, known.id)

    model = ModelVersion(
        version=details["version"],
        algorithm=details["algorithm"],
        artifact_sha256=details["model_sha256"],
        decision_threshold=details["threshold"],
        importance=details["importance"],
        trained_at=datetime.fromisoformat(details["created_at"]),
    )
    results = {"cross_validation": details["cross_validation"]["models"][details["algorithm"]]}
    test_file = saved.folder / TEST_RESULTS_FILE
    if test_file.is_file():
        results["test"] = json.loads(test_file.read_text(encoding="utf-8"))["metrics"]
    model.metrics = [
        ModelMetric(dataset=dataset, metric_name=name, metric_value=values[name])
        for dataset, values in results.items()
        for name in METRICS
    ]
    session.add(model)
    session.flush()
    return activate(session, model.id)


def activate(session: Session, model_id: int, user_id: uuid.UUID | None = None) -> ModelVersion:
    model = session.get(ModelVersion, model_id)
    if model is None:
        raise NotFoundError("Model version not found")
    if not model.is_active:
        session.execute(update(ModelVersion).where(ModelVersion.is_active).values(is_active=False))
        model.is_active = True
        audit.record(session, user_id, "activate", "model_version", model.version)
    session.commit()
    return model
