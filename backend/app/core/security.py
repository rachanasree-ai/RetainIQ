"""Passwords, tokens and login limits."""

import hashlib
import secrets
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.core.errors import TooManyAttemptsError, UnauthorizedError

ALGORITHM = "HS256"
PASSWORD_CHECKS_AT_ONCE = 2  # each needs about 64 MB of memory
_hasher = PasswordHash.recommended()  # Argon2id
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe())
_turns = threading.Semaphore(PASSWORD_CHECKS_AT_ONCE)


def hash_password(password: str) -> str:
    with _turns:
        return _hasher.hash(password)


def verify_password(password: str, stored_hash: str | None) -> bool:
    """With no stored hash, do the same slow work anyway.

    Otherwise a fast answer would reveal that the email address has no account.
    """
    with _turns:
        matches = _hasher.verify(password, stored_hash or _DUMMY_HASH)
    return matches and stored_hash is not None


def create_access_token(user_id: uuid.UUID, *, secret: str, minutes: int) -> str:
    now = datetime.now(UTC)
    claims = {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=minutes)}
    return jwt.encode(claims, secret, algorithm=ALGORITHM)


def read_access_token(token: str, *, secret: str) -> uuid.UUID:
    try:
        # Naming the algorithm matters: the token must not be able to choose its own.
        claims = jwt.decode(
            token, secret, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]}
        )
        return uuid.UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError) as error:
        raise UnauthorizedError("Your session has expired. Sign in again.") from error


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    """Tokens are long and random, so a fast hash is enough. Passwords need a slow one."""
    return hashlib.sha256(token.encode()).hexdigest()


class LoginLimiter:
    """Blocks a login after too many failures. Kept in memory, so it suits one server process."""

    def __init__(self, failures: int = 5, window_seconds: int = 15 * 60):
        self._limit = failures
        self._window = window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        with self._lock:
            self._forget_old(key)
            if len(self._failures.get(key, ())) >= self._limit:
                raise TooManyAttemptsError("Too many failed attempts. Try again in 15 minutes.")

    def record_failure(self, key: str) -> None:
        with self._lock:
            self._failures[key].append(time.monotonic())

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)

    def _forget_old(self, key: str) -> None:
        attempts = self._failures.get(key)
        if attempts is None:
            return
        while attempts and attempts[0] < time.monotonic() - self._window:
            attempts.popleft()
        if not attempts:
            del self._failures[key]
