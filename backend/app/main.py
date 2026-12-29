"""Build the web application.

Start it with: python -m uvicorn app.main:create_app --factory --reload
"""

import logging
import time
import uuid
from typing import Any

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.exc import DataError, OperationalError
from sqlalchemy.orm import sessionmaker
from starlette.exceptions import HTTPException

from app.api import (
    auth,
    campaigns,
    customers,
    operations,
    predictions,
    recommendations,
    revenue,
    system,
    users,
)
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging, request_id
from app.core.security import LoginLimiter
from app.db.session import build_engine
from app.services.auth import jwt_secret
from app.services.model_provider import ModelProvider

logger = logging.getLogger("app.requests")
FORM_OVERHEAD = 64 * 1024  # an upload is slightly larger than the file inside it


def create_app(settings: Settings | None = None) -> FastAPI:
    configure_logging()
    settings = settings or get_settings()
    jwt_secret(settings)  # stop now, with a clear message, if the secret is missing

    app = FastAPI(
        title="RetainIQ API",
        version="1.0.0",
        description="Customer churn prediction, revenue intelligence and retention.",
    )
    app.state.settings = settings
    app.state.session_factory = sessionmaker(build_engine(settings), expire_on_commit=False)
    app.state.models = ModelProvider(settings)
    app.state.login_limiter = LoginLimiter()

    _add_error_handlers(app)
    app.middleware("http")(_handle_request)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["X-Request-ID"],
    )

    api = APIRouter(prefix="/api/v1")
    for router in (
        auth.router,
        users.router,
        customers.router,
        predictions.router,
        revenue.router,
        recommendations.router,
        campaigns.router,
        operations.segments_router,
        operations.monitoring_router,
        operations.reports_router,
        operations.notifications_router,
        operations.settings_router,
        system.audit_router,
        system.health_router,
    ):
        api.include_router(router)
    app.include_router(api)

    @app.get("/", include_in_schema=False)
    def home() -> RedirectResponse:
        """There is no page here, so show the API documentation instead."""
        return RedirectResponse("/docs")

    return app


async def _handle_request(request: Request, call_next):
    """Give each request an ID, log it, and turn unexpected errors into a safe answer."""
    request_id.set(uuid.uuid4().hex[:12])
    started = time.perf_counter()
    limit = request.app.state.settings.max_upload_mb * 1024 * 1024 + FORM_OVERHEAD
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > limit:
        response = _error(413, "file_too_large", "The request is too large")
    else:
        try:
            response = await call_next(request)
        except Exception:
            # The details go to the log. The user only learns the ID to report.
            logger.exception("Unexpected error")
            response = _error(500, "internal_error", "Something went wrong on our side")
    response.headers["X-Request-ID"] = request_id.get()
    # The path only: search terms after "?" may identify a customer.
    fields = {
        "method": request.method,
        "path": request.url.path,
        "status": response.status_code,
        "milliseconds": round((time.perf_counter() - started) * 1000),
    }
    logger.info("request", extra={"fields": fields})
    return response


def _add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    def app_error(_: Request, error: AppError) -> JSONResponse:
        return _error(error.status, error.code, error.message, error.details)

    @app.exception_handler(HTTPException)
    def http_error(_: Request, error: HTTPException) -> JSONResponse:
        return _error(error.status_code, "http_error", str(error.detail))

    @app.exception_handler(RequestValidationError)
    def validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
        # The rejected value is left out on purpose: it could be a password.
        problems = [
            {"field": ".".join(str(part) for part in item["loc"]), "message": item["msg"]}
            for item in error.errors()
        ]
        return _error(422, "invalid_input", "Some fields are not valid", problems)

    @app.exception_handler(DataError)
    def unstorable_value(_: Request, error: DataError) -> JSONResponse:
        # For example an ID beyond the number range, or a character PostgreSQL cannot hold.
        return _error(422, "invalid_input", "A value cannot be stored or searched for")

    @app.exception_handler(OperationalError)
    def database_error(_: Request, error: OperationalError) -> JSONResponse:
        logger.error("Database problem: %s", type(error.orig).__name__)
        return _error(
            503, "database_unavailable", "The database is not reachable. Is Supabase paused?"
        )


def _error(status: int, code: str, message: str, details: Any = None) -> JSONResponse:
    body = {"code": code, "message": message, "details": details, "request_id": request_id.get()}
    return JSONResponse({"error": body}, status_code=status)
