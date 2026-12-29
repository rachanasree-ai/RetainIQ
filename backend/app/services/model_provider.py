"""Keep the loaded model in memory: reading it from disk on every request would be slow."""

import threading

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import ServiceUnavailableError
from app.ml.predictor import ChurnPredictor
from app.ml.registry import ModelNotAvailableError
from app.models import ModelVersion


class ModelProvider:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._loaded: ChurnPredictor | None = None
        self._lock = threading.Lock()

    def active(self, session: Session) -> tuple[ModelVersion, ChurnPredictor]:
        version = session.scalar(select(ModelVersion).where(ModelVersion.is_active))
        if version is None:
            raise ServiceUnavailableError("No model is active. Run: python -m app.cli seed")
        with self._lock:
            if self._loaded is None or self._loaded.version != version.version:
                try:
                    self._loaded = ChurnPredictor.load(self._settings, version.version)
                except ModelNotAvailableError as error:
                    raise ServiceUnavailableError(
                        f"The file of model {version.version} is missing or changed"
                    ) from error
            return version, self._loaded
