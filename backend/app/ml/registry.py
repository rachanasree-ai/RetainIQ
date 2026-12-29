"""Save and load trained models, each in its own versioned folder."""

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import joblib
import pandas as pd
from sklearn.base import BaseEstimator

MODEL_FILE = "model.joblib"
METADATA_FILE = "metadata.json"


class ModelNotAvailableError(Exception):
    """No usable model: none was trained, or its file does not match its record."""


@dataclass(frozen=True)
class SavedModel:
    folder: Path
    model: BaseEstimator
    background: pd.DataFrame
    metadata: dict


def file_fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_model(
    models_dir: Path, model: BaseEstimator, background: pd.DataFrame, details: dict
) -> SavedModel:
    created = datetime.now(UTC)
    version = created.strftime("churn-%Y%m%d-%H%M%S-%f")
    folder = models_dir / version
    folder.mkdir(parents=True)
    joblib.dump({"model": model, "background": background}, folder / MODEL_FILE)
    metadata = {
        "version": version,
        "created_at": created.isoformat(timespec="seconds"),
        "model_sha256": file_fingerprint(folder / MODEL_FILE),
        **details,
    }
    # Written last: a folder with metadata is a complete model.
    (folder / METADATA_FILE).write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return SavedModel(folder, model, background, metadata)


def load_model(models_dir: Path, version: str | None = None) -> SavedModel:
    """Load one version, or the newest. Only load files you created: joblib can run code."""
    complete = sorted(path.parent for path in models_dir.glob(f"*/{METADATA_FILE}"))
    if version is not None:
        complete = [folder for folder in complete if folder.name == version]
    if not complete:
        wanted = f"version {version}" if version else "any model"
        raise ModelNotAvailableError(f"Cannot find {wanted}. Run: python -m app.cli train")

    folder = complete[-1]
    metadata = json.loads((folder / METADATA_FILE).read_text(encoding="utf-8"))
    if file_fingerprint(folder / MODEL_FILE) != metadata["model_sha256"]:
        raise ModelNotAvailableError(f"{folder.name}: the model file does not match its record")
    content = joblib.load(folder / MODEL_FILE)
    return SavedModel(folder, content["model"], content["background"], metadata)
