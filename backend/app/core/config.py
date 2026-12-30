"""Application settings, read from environment variables or a .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_prefix="RETAINIQ_",
        extra="ignore",
        env_ignore_empty=True,  # "NAME=" in .env means "not set"
    )

    data_dir: Path = PROJECT_ROOT / "data"
    eda_dir: Path = PROJECT_ROOT / "docs" / "eda"
    model_report_dir: Path = PROJECT_ROOT / "docs" / "model"
    models_dir: Path = PROJECT_ROOT / "backend" / "artifacts" / "models"
    random_seed: int = 42
    test_size: float = Field(default=0.2, gt=0, lt=1)
    parallel_jobs: int = Field(default=4, ge=1)

    # Business assumptions, not facts. Only the ratio of the two costs matters.
    cost_missed_churner: float = Field(default=3, gt=0)
    cost_unneeded_contact: float = Field(default=1, gt=0)

    risk_medium_from: float = Field(default=0.30, gt=0, lt=1)
    risk_high_from: float = Field(default=0.70, gt=0, lt=1)

    # Secrets have no default, so a missing one is noticed. SecretStr hides them in logs.
    database_url: SecretStr | None = None
    database_password: SecretStr | None = None
    jwt_secret: SecretStr | None = Field(default=None, min_length=32)

    access_token_minutes: int = Field(default=15, ge=1)
    refresh_token_days: int = Field(default=7, ge=1)
    allow_sign_up: bool = True  # set to false to let only existing accounts in
    cookie_secure: bool = False  # set to true when the site is served over HTTPS
    allowed_origins: list[str] = ["http://localhost:5173"]
    max_upload_mb: int = Field(default=5, ge=1)

    @model_validator(mode="after")
    def _check_risk_limits(self) -> "Settings":
        if self.risk_medium_from >= self.risk_high_from:
            raise ValueError("risk_medium_from must be lower than risk_high_from")
        return self

    @property
    def raw_csv(self) -> Path:
        return self.data_dir / "raw" / "telco_customer_churn.csv"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"


@lru_cache
def get_settings() -> Settings:
    """Build the settings once and reuse them."""
    return Settings()
