"""Typed application errors mapped to HTTP responses."""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str, *, details: Any | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class NotFound(AppError):
    status_code = 404
    code = "not_found"


class AuthenticationError(AppError):
    status_code = 401
    code = "authentication_failed"


class AuthorizationError(AppError):
    status_code = 403
    code = "not_authorized"


class ValidationError(AppError):
    status_code = 422
    code = "validation_error"


class Conflict(AppError):
    status_code = 409
    code = "conflict"


class FeatureDisabled(AppError):
    status_code = 403
    code = "feature_disabled"


class SystemDisabled(AppError):
    status_code = 503
    code = "system_disabled"


class AgentUnavailable(AppError):
    status_code = 503
    code = "agent_unavailable"


class ModelProviderNotConfigured(AppError):
    """Raised when no server-side model credentials exist (plan section 26)."""

    status_code = 503
    code = "model_provider_not_configured"


class UpstreamModelError(AppError):
    status_code = 502
    code = "upstream_model_error"


class SafetyBlocked(AppError):
    status_code = 409
    code = "safety_blocked"


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        body: dict[str, Any] = {
            "error": {
                "code": exc.code,
                "message": exc.message,
            }
        }
        if exc.details is not None:
            body["error"]["details"] = exc.details
        return JSONResponse(status_code=exc.status_code, content=body)

    @app.exception_handler(Exception)
    async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        # Never leak internals to the client; full trace goes to server logs.
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "internal_error", "message": "Unexpected server error."}},
        )
