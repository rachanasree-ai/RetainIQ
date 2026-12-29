"""Errors that services raise and the API turns into a response. Services never mention HTTP."""

from typing import Any, ClassVar


class AppError(Exception):
    status: ClassVar[int] = 400
    code: ClassVar[str] = "bad_request"

    def __init__(self, message: str, details: Any = None):
        self.message = message
        self.details = details
        super().__init__(message)


class UnauthorizedError(AppError):
    status, code = 401, "unauthorized"


class PermissionDeniedError(AppError):
    status, code = 403, "permission_denied"


class NotFoundError(AppError):
    status, code = 404, "not_found"


class ConflictError(AppError):
    status, code = 409, "conflict"


class FileTooLargeError(AppError):
    status, code = 413, "file_too_large"


class InvalidInputError(AppError):
    status, code = 422, "invalid_input"


class TooManyAttemptsError(AppError):
    status, code = 429, "too_many_attempts"


class ServiceUnavailableError(AppError):
    status, code = 503, "service_unavailable"
