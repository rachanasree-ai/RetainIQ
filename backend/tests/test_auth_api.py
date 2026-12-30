"""Accounts, sessions and roles, through the real API."""

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core import security
from app.core.security import LoginLimiter, create_access_token
from app.models import RoleName

PASSWORD = "a long test phrase"
AUTH = "/api/v1/auth"


@pytest.fixture
def account(client):
    body = {"email": "Person@Example.com", "password": PASSWORD, "full_name": " Asha "}
    response = client.post(f"{AUTH}/register", json=body)
    assert response.status_code == 201
    return response.json()


def login(client, password=PASSWORD, email="person@example.com"):
    return client.post(f"{AUTH}/login", json={"email": email, "password": password})


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_registration_never_gives_a_higher_role(client):
    body = {"email": "x@example.com", "password": PASSWORD, "full_name": "X", "role": "admin"}
    assert client.post(f"{AUTH}/register", json=body).json()["role"] == RoleName.MANAGER


def test_with_sign_up_off_existing_accounts_still_sign_in(client, account):
    client.app.state.settings = client.app.state.settings.model_copy(
        update={"allow_sign_up": False}
    )
    body = {"email": "new@example.com", "password": PASSWORD, "full_name": "New"}
    assert client.post(f"{AUTH}/register", json=body).status_code == 403
    assert login(client).status_code == 200
    assert login(client, email="new@example.com").status_code == 401


def test_an_email_can_be_used_once_in_any_letter_case(client, account):
    assert account["email"] == "person@example.com"
    assert account["full_name"] == "Asha"
    body = {"email": "PERSON@example.com", "password": PASSWORD, "full_name": "Other"}
    assert client.post(f"{AUTH}/register", json=body).status_code == 409


def test_login_gives_access_and_hides_the_refresh_token(client, account):
    response = login(client)
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert "refresh" not in response.text
    profile = client.get("/api/v1/users/me", headers=bearer(response.json()["access_token"]))
    assert profile.json()["id"] == account["id"]
    assert "password" not in profile.text


def test_wrong_password_and_unknown_email_look_the_same(client, account):
    wrong, unknown = login(client, "not the password"), login(client, email="no@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


def test_repeated_failures_block_even_the_right_password(client, account):
    for _ in range(5):
        login(client, "not the password")
    assert login(client).status_code == 429


def test_old_failures_are_forgotten(monkeypatch):
    now = 0.0
    monkeypatch.setattr("app.core.security.time.monotonic", lambda: now)
    limiter = LoginLimiter(failures=1, window_seconds=60)
    limiter.record_failure("key")
    now = 61.0
    limiter.check("key")


def test_a_rejected_password_is_not_repeated_in_the_answer(client):
    body = {"email": "x@example.com", "password": "tooshort", "full_name": "X"}
    response = client.post(f"{AUTH}/register", json=body)
    assert response.status_code == 422
    assert "tooshort" not in response.text


def test_a_used_refresh_token_ends_the_whole_login(client, account):
    first = login(client).cookies["retainiq_refresh"]
    assert client.post(f"{AUTH}/refresh").status_code == 200
    second = client.cookies["retainiq_refresh"]
    assert second != first

    thief = TestClient(client.app, cookies={"retainiq_refresh": first})
    assert thief.post(f"{AUTH}/refresh").status_code == 401
    assert client.post(f"{AUTH}/refresh").status_code == 401  # the newest one ended too


def test_logout_ends_the_session(client, account):
    token = login(client).cookies["retainiq_refresh"]
    assert client.post(f"{AUTH}/logout").status_code == 204
    copy = TestClient(client.app, cookies={"retainiq_refresh": token})
    assert copy.post(f"{AUTH}/refresh").status_code == 401


def test_changing_the_password_signs_out_everywhere(client, account):
    headers = bearer(login(client).json()["access_token"])
    url = "/api/v1/users/me/password"
    new = "another long phrase"
    wrong = {"current_password": "guess", "new_password": new}
    assert client.post(url, json=wrong, headers=headers).status_code == 422
    right = {"current_password": PASSWORD, "new_password": new}
    assert client.post(url, json=right, headers=headers).status_code == 204
    assert client.post(f"{AUTH}/refresh").status_code == 401
    assert login(client).status_code == 401
    assert login(client, new).status_code == 200


def test_forged_and_expired_tokens_are_refused(client, api_settings, add_user):
    user_id = add_user(RoleName.ADMIN).id
    secret = api_settings.jwt_secret.get_secret_value()
    claims = {"sub": str(user_id), "exp": datetime.now(UTC) + timedelta(minutes=5)}
    tokens = {
        "valid": create_access_token(user_id, secret=secret, minutes=5),
        "expired": create_access_token(user_id, secret=secret, minutes=-1),
        "other secret": create_access_token(user_id, secret="x" * 40, minutes=5),
        "unsigned": jwt.encode(claims, None, algorithm="none"),
        "no expiry": jwt.encode({"sub": str(user_id)}, secret, algorithm="HS256"),
        "unknown user": create_access_token(uuid.uuid4(), secret=secret, minutes=5),
        "nonsense": "abc",
    }
    accepted = [
        name
        for name, token in tokens.items()
        if client.get("/api/v1/users/me", headers=bearer(token)).status_code == 200
    ]
    assert accepted == ["valid"]


def test_role_and_access_changes_take_effect_at_once(admin, manager):
    user_id = manager.get("/api/v1/users/me").json()["id"]
    url = f"/api/v1/users/{user_id}"
    assert manager.get("/api/v1/models").status_code == 403
    assert admin.patch(url, json={"role": "analyst"}).json()["role"] == "analyst"
    assert manager.get("/api/v1/models").status_code == 200
    admin.patch(url, json={"is_active": False})
    assert manager.get("/api/v1/users/me").status_code == 401


def test_an_administrator_cannot_lock_themselves_out(admin):
    me = admin.get("/api/v1/users/me").json()["id"]
    assert admin.patch(f"/api/v1/users/{me}", json={"is_active": False}).status_code == 409


def test_users_are_listed_for_administrators_and_can_rename_themselves(admin, manager):
    assert (
        manager.patch("/api/v1/users/me", json={"full_name": "Ravi"}).json()["full_name"] == "Ravi"
    )
    listed = admin.get("/api/v1/users").json()
    assert listed["total"] == 2
    assert "Ravi" in [user["full_name"] for user in listed["items"]]


def test_the_activity_log_names_the_person(admin, manager):
    email = manager.get("/api/v1/users/me").json()["email"]
    user_id = manager.get("/api/v1/users/me").json()["id"]
    admin.patch(f"/api/v1/users/{user_id}", json={"role": "analyst"})
    newest = admin.get("/api/v1/audit-logs").json()["items"][0]
    assert newest["user_email"] == admin.get("/api/v1/users/me").json()["email"] != email
    assert newest["changes"] == {"role": ["customer_success_manager", "analyst"]}


ID = uuid.uuid4()
RESTRICTED = [
    ("GET", "/users", {"admin"}),
    ("PATCH", f"/users/{ID}", {"admin"}),
    ("GET", "/audit-logs", {"admin"}),
    ("DELETE", f"/customers/{ID}", {"admin", "analyst"}),
    ("POST", "/ingestion/jobs", {"admin", "analyst"}),
    ("GET", f"/ingestion/jobs/{ID}", {"admin", "analyst"}),
    ("POST", "/predictions/batch", {"admin", "analyst"}),
    ("GET", "/models", {"admin", "analyst"}),
    ("POST", "/models/1/activate", {"admin", "analyst"}),
]


@pytest.mark.parametrize(("method", "path", "allowed"), RESTRICTED)
def test_restricted_actions_need_the_right_role(sign_in, method, path, allowed):
    for role, name in [
        (RoleName.ADMIN, "admin"),
        (RoleName.ANALYST, "analyst"),
        (RoleName.MANAGER, "manager"),
    ]:
        refused = sign_in(role).request(method, f"/api/v1{path}").status_code == 403
        assert refused == (name not in allowed), name


def test_many_logins_at_once_check_only_a_few_passwords_together(monkeypatch):
    """Each check needs about 64 MB, so twenty together would crash a small server."""
    running, most, lock = 0, 0, threading.Lock()

    class SlowHasher:
        def verify(self, *_):
            nonlocal running, most
            with lock:
                running += 1
                most = max(most, running)
            time.sleep(0.01)
            with lock:
                running -= 1
            return True

        def hash(self, _):
            return "hash" if self.verify() else ""

    monkeypatch.setattr(security, "_hasher", SlowHasher())
    with ThreadPoolExecutor(20) as pool:
        checks = [pool.submit(security.verify_password, "x", "y") for _ in range(10)]
        checks += [pool.submit(security.hash_password, "x") for _ in range(10)]
        assert all(check.result() for check in checks)
    assert most == security.PASSWORD_CHECKS_AT_ONCE
