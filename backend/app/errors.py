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
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.suggestion = suggestion
        self.status = status
        self.headers = headers


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    def app_error(_: Request, exc: AppError) -> JSONResponse:
        body = {"code": exc.code, "message": exc.message, "suggestion": exc.suggestion}
        return JSONResponse(body, status_code=exc.status, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    def invalid_input(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Never echo the submitted values: they can contain passwords.
        errors = [
            {"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]}
            for e in exc.errors()
        ]
        body = {
            "code": "INVALID_INPUT",
            "message": "; ".join(f"{e['field'] or 'body'}: {e['message']}" for e in errors),
            "suggestion": "Fix the listed fields and try again.",
            "errors": errors,
        }
        return JSONResponse(body, status_code=422)
