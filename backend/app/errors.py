from collections.abc import Sequence
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class AppError(Exception):
    """Business error shared by every interface: {code, message, suggestion}."""

    def __init__(
        self,
        code: str,
        message: str,
        suggestion: str,
        status: int = 400,
        headers: dict[str, str] | None = None,
        details: dict[str, str] | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.suggestion = suggestion
        self.status = status
        self.headers = headers
        self.details = details or {}  # further fields of the body


def error_body(exc: AppError) -> dict[str, str]:
    return {
        "code": exc.code,
        "message": exc.message,
        "suggestion": exc.suggestion,
        **exc.details,
    }


def validation_body(errors: Sequence[Any], skip: int = 0) -> dict[str, Any]:
    """INVALID_INPUT from pydantic errors. `skip` drops leading location parts such as "body".

    Never echoes the submitted values: they can contain passwords.
    """
    fields = [
        {"field": ".".join(str(p) for p in e["loc"][skip:]), "message": e["msg"]} for e in errors
    ]
    return {
        "code": "INVALID_INPUT",
        "message": "; ".join(f"{e['field'] or 'body'}: {e['message']}" for e in fields),
        "suggestion": "Fix the listed fields and try again.",
        "errors": fields,
    }


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    def app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(error_body(exc), status_code=exc.status, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    def invalid_input(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(validation_body(exc.errors(), skip=1), status_code=422)
