import uuid

import numpy as np
import pandas as pd
import pixeltable_pgserver
import pytest
from fastapi.testclient import TestClient
from sklearn.linear_model import LogisticRegression
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.security import create_access_token
from app.db.session import build_engine
from app.main import create_app
from app.ml import model_workflow, schema, training
from app.ml.cleaning import clean
from app.ml.dataset import prepare_dataset
from app.models import ROLE_IDS, RoleName, User
from app.services import models as model_service
from app.services.customers import CustomerService
from app.services.model_provider import ModelProvider
from app.services.predictions import PredictionService
from app.services.revenue import RevenueService
from app.setup import migrate

VALID_ROW = {
    "customerID": "0000-AAAAA",
    "gender": "Female",
    "SeniorCitizen": "0",
    "Partner": "Yes",
    "Dependents": "No",
    "tenure": "12",
    "PhoneService": "Yes",
    "MultipleLines": "No",
    "InternetService": "DSL",
    "OnlineSecurity": "Yes",
    "OnlineBackup": "No",
    "DeviceProtection": "No",
    "TechSupport": "Yes",
    "StreamingTV": "No",
    "StreamingMovies": "No",
    "Contract": "One year",
    "PaperlessBilling": "Yes",
    "PaymentMethod": "Mailed check",
    "MonthlyCharges": "50.0",
    "TotalCharges": "600.0",
    "Churn": "No",
}


@pytest.fixture
def make_raw():
    """Build a valid raw frame; each dict passed in overrides fields of one customer."""

    def build(*overrides: dict) -> pd.DataFrame:
        rows = [
            VALID_ROW | {schema.ID_RAW: f"{number:04d}-AAAAA"} | override
            for number, override in enumerate(overrides or ({},))
        ]
        return pd.DataFrame(rows, dtype="str")

    return build


@pytest.fixture(scope="session")
def raw_customers() -> pd.DataFrame:
    """400 invented customers whose churn really depends on contract, internet and tenure."""
    random = np.random.default_rng(0)
    rows = []
    for number in range(400):
        tenure = int(random.integers(0, 73))
        contract = random.choice(["Month-to-month", "One year", "Two year"])
        internet = random.choice(["DSL", "Fiber optic"])
        score = 0.5 + 1.5 * (contract == "Month-to-month") + (internet == "Fiber optic")
        chance = 1 / (1 + np.exp(-(score - 0.9 * np.log1p(tenure))))
        charge = 45.0 + 25 * (internet == "Fiber optic")
        rows.append(
            VALID_ROW
            | {
                "customerID": f"{number:04d}-SYNTH",
                "gender": random.choice(["Female", "Male"]),
                "SeniorCitizen": random.choice(["0", "1"]),
                "tenure": str(tenure),
                "Contract": contract,
                "InternetService": internet,
                "OnlineBackup": random.choice(["No", "Yes"]),
                "MonthlyCharges": str(charge),
                "TotalCharges": str(charge * tenure),
                "Churn": "Yes" if random.random() < chance else "No",
            }
        )
    return pd.DataFrame(rows, dtype="str")


@pytest.fixture(scope="session")
def customers(raw_customers) -> pd.DataFrame:
    return clean(raw_customers)[0]


@pytest.fixture(scope="session")
def ml_settings(tmp_path_factory, raw_customers):
    root = tmp_path_factory.mktemp("workflow")
    settings = Settings(
        data_dir=root / "data",
        models_dir=root / "models",
        model_report_dir=root / "report",
        parallel_jobs=1,
        _env_file=None,
    )
    settings.raw_csv.parent.mkdir(parents=True)
    raw_customers.to_csv(settings.raw_csv, index=False)
    prepare_dataset(settings)
    return settings


@pytest.fixture(scope="session")
def saved_model(ml_settings):
    """Train with the test file hidden: training must succeed without ever opening it."""
    test_file = ml_settings.processed_dir / "test.csv"
    hidden = test_file.rename(test_file.with_suffix(".hidden"))
    small = [
        training.Candidate(
            label, LogisticRegression(), {"alpha": [1, 10]}, 2, {"class_weight": "balanced"}
        )
        for label in ("Model A", "Model B")
    ]
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(training, "build_candidates", lambda *_: small)
        result = model_workflow.train_and_save(ml_settings)
    hidden.rename(test_file)
    return result


@pytest.fixture(scope="session")
def database_url(tmp_path_factory):
    """A private PostgreSQL that exists only while the tests run. Supabase is never used here."""
    server = pixeltable_pgserver.get_server(
        tmp_path_factory.mktemp("postgres"), cleanup_mode="delete"
    )
    yield server.get_uri()
    server.cleanup()


@pytest.fixture(scope="session")
def api_settings(database_url, ml_settings):
    return ml_settings.model_copy(
        update=Settings(
            database_url=database_url,
            jwt_secret="only-for-tests-" * 3,
            _env_file=None,
        ).model_dump(include={"database_url", "jwt_secret"})
    )


@pytest.fixture(scope="session")
def engine(api_settings):
    engine = build_engine(api_settings)
    migrate(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(engine):
    """Everything a test saves is rolled back afterwards, even what the code commits."""
    with engine.connect() as connection:
        transaction = connection.begin()
        yield sessionmaker(
            connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        transaction.rollback()


@pytest.fixture
def session(session_factory) -> Session:
    with session_factory() as session:
        yield session


@pytest.fixture
def client(api_settings, session_factory) -> TestClient:
    """Calls the real application, without a signed-in user."""
    app = create_app(api_settings)
    app.state.session_factory = session_factory
    return TestClient(app)


@pytest.fixture
def add_user(session):
    def add(role: RoleName) -> User:
        user = User(
            email=f"{uuid.uuid4().hex}@example.com",
            password_hash="not used: these tests skip the login",
            full_name="Test Person",
            role_id=ROLE_IDS[role],
        )
        session.add(user)
        session.commit()
        return user

    return add


@pytest.fixture
def sign_in(client, api_settings, add_user):
    """Return a client that is signed in with the given role."""

    def build(role: RoleName) -> TestClient:
        token = create_access_token(
            add_user(role).id, secret=api_settings.jwt_secret.get_secret_value(), minutes=5
        )
        return TestClient(client.app, headers={"Authorization": f"Bearer {token}"})

    return build


@pytest.fixture
def admin(sign_in) -> TestClient:
    return sign_in(RoleName.ADMIN)


@pytest.fixture
def analyst(sign_in) -> TestClient:
    return sign_in(RoleName.ANALYST)


@pytest.fixture
def manager(sign_in) -> TestClient:
    return sign_in(RoleName.MANAGER)


@pytest.fixture
def active_model(session, api_settings, saved_model):
    return model_service.register_latest(session, api_settings)


@pytest.fixture
def scored_customers(session, customers, active_model, api_settings) -> list:
    """All invented customers in the database, scored once. Highest expected loss first."""
    CustomerService(session).add_new(customers, "import")
    session.commit()
    PredictionService(session, ModelProvider(api_settings)).score_all(None)
    return RevenueService(session).priorities(page=1, page_size=100)[0]


@pytest.fixture
def new_customer():
    """A valid request body. Arguments replace customer fields; `plan` replaces plan fields."""

    def build(external_id: str = "TEST-1", plan: dict | None = None, **changes) -> dict:
        return {
            "external_id": external_id,
            "gender": "Female",
            "is_senior": False,
            "has_partner": True,
            "has_dependents": False,
            "subscription": {
                "contract_type": "Month-to-month",
                "internet_service": "Fiber optic",
                "payment_method": "Electronic check",
                "paperless_billing": True,
                "tenure_months": 3,
                "monthly_charges": "80.50",
                "total_charges": "241.50",
                "service_options": {"phone_service": True, "streaming_tv": True},
            }
            | (plan or {}),
        } | changes

    return build
