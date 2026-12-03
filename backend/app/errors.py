"""Uniform error responses: every failure returns {"error": {"code", "message"}}."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from neo4j.exceptions import ServiceUnavailable
from sqlalchemy.exc import OperationalError


class AppError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class BadRequestError(AppError):
    status_code = 400
    code = "bad_request"


class ConflictError(AppError):
    """The request is valid but the object's current state doesn't allow it."""

    status_code = 409
    code = "conflict"


class UpstreamUnavailableError(AppError):
    """A dependency (database, LLM provider) did not respond."""

    status_code = 503
    code = "upstream_unavailable"


def _body(exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _handle(_: Request, exc: AppError) -> JSONResponse:
        return _body(exc)

    # A database that is down is an upstream problem (503), not a bug in our code (500)
    @app.exception_handler(ServiceUnavailable)
    async def _neo4j_down(_: Request, exc: ServiceUnavailable) -> JSONResponse:
        return _body(UpstreamUnavailableError(f"graph database unavailable: {exc}"))

    @app.exception_handler(OperationalError)
    async def _pg_down(_: Request, exc: OperationalError) -> JSONResponse:
        return _body(UpstreamUnavailableError("relational database unavailable"))
