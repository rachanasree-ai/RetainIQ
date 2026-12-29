"""Behaviour shared by every endpoint: access, errors, logs and settings."""

import json
import re
import uuid

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.core.errors import ServiceUnavailableError
from app.core.logging import configure_logging
from app.db.session import DatabaseNotConfiguredError, build_url
from app.main import create_app

PUBLIC = {
    "/api/v1/auth/register",
    "/api/v1/auth/login",
    "/api/v1/auth/refresh",
    "/api/v1/auth/logout",
    "/api/v1/health/live",
    "/api/v1/health/ready",
}
SUPABASE = "postgresql://postgres.ref:[YOUR-PASSWORD]@aws-0-x.pooler.supabase.com:5432/postgres"


def test_everything_else_needs_a_login(client):
    checked = 0
    for path, methods in client.app.openapi()["paths"].items():
        if path in PUBLIC:
            continue
        url = re.sub(r"\{(\w+)\}", lambda m: "1" if m[1] in NUMBERED else str(uuid.uuid4()), path)
        for method in methods:
            assert client.request(method, url).status_code == 401, (method, path)
            checked += 1
    assert checked >= 20


NUMBERED = {"prediction_id", "model_id"}


def test_health(client, active_model):
    assert client.get("/api/v1/health/live").json() == {"status": "ok"}
    assert client.get("/api/v1/health/ready").json()["model_version"] == active_model.version


def test_the_main_address_opens_the_documentation(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "/docs"
    assert client.get("/docs").status_code == 200
    assert "/" not in client.app.openapi()["paths"]


def test_not_ready_without_a_model(client):
    assert client.get("/api/v1/health/ready").status_code == 503


def test_unexpected_errors_hide_their_details(client, manager, monkeypatch, capsys):
    configure_logging()
    monkeypatch.setattr("app.api.revenue.RevenueService.summary", lambda _: 1 / 0)
    response = manager.get("/api/v1/revenue/summary")
    assert response.status_code == 500
    assert "division" not in response.text
    entries = [json.loads(line) for line in capsys.readouterr().err.splitlines()]
    failure = next(entry for entry in entries if entry["level"] == "ERROR")
    assert "ZeroDivisionError" in failure["error"]
    assert failure["request_id"] == response.json()["error"]["request_id"]
    assert failure["request_id"] == response.headers["X-Request-ID"]


def test_search_terms_are_not_logged(manager, capsys):
    configure_logging()
    manager.get("/api/v1/customers", params={"search": "PRIVATE-7"})
    lines = capsys.readouterr().err.splitlines()
    # The test's own HTTP client logs here too. Only the server's lines matter.
    entries = [entry for line in lines if "httpx" not in (entry := json.loads(line))["logger"]]
    assert "/api/v1/customers" in [entry.get("path") for entry in entries]
    assert "PRIVATE-7" not in json.dumps(entries)


def test_values_the_database_cannot_hold_are_a_client_error(manager, analyst):
    assert manager.get("/api/v1/customers", params={"search": "\x00"}).status_code == 422
    assert analyst.post("/api/v1/models/99999999999/activate").status_code == 422


def test_an_unreachable_database_gives_503(api_settings, client):
    unreachable = SecretStr("postgresql://user:hidden-word@127.0.0.1:1/none")
    app = create_app(api_settings.model_copy(update={"database_url": unreachable}))
    client.app.state.session_factory = app.state.session_factory
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert "hidden-word" not in response.text


def test_only_our_website_may_call_the_api(client):
    def allowed(origin):
        headers = {"Origin": origin, "Access-Control-Request-Method": "GET"}
        response = client.options("/api/v1/customers", headers=headers)
        return response.headers.get("access-control-allow-origin")

    assert allowed("http://localhost:5173") == "http://localhost:5173"
    assert allowed("https://evil.example") is None


def test_the_app_needs_a_signing_secret():
    with pytest.raises(ServiceUnavailableError, match="JWT_SECRET"):
        create_app(Settings(database_url=SUPABASE, _env_file=None))


def test_supabase_string_works_as_copied():
    url = build_url(
        Settings(database_url=SUPABASE, database_password="p@ss/w:rd#1", _env_file=None)
    )
    assert url.password == "p@ss/w:rd#1"
    assert url.drivername == "postgresql+psycopg"
    assert url.query["sslmode"] == "require"


@pytest.mark.parametrize("value", [None, " ", "not an address", SUPABASE])
def test_incomplete_connection_details_are_explained(value):
    with pytest.raises(DatabaseNotConfiguredError, match="RETAINIQ_DATABASE"):
        build_url(Settings(database_url=value, _env_file=None))
