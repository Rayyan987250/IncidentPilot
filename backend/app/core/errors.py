import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

_log = logging.getLogger("incidentpilot.api")


def _error_payload(
    *,
    error: str,
    type_: str,
    code: str | None = None,
    details: object | None = None,
) -> dict[str, object]:
    payload: dict[str, object] = {"error": error, "type": type_}
    if code:
        payload["code"] = code
    if details is not None:
        payload["details"] = details
    return payload


class IncidentPilotError(Exception):
    def __init__(self, message: str, status_code: int = 500) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(IncidentPilotError)
    async def handle_app_error(_request: Request, exc: IncidentPilotError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(
                error=exc.message,
                type_=getattr(exc, "error_type", "application_error"),
                code=getattr(exc, "code", None),
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation(_request: Request, exc: RequestValidationError) -> JSONResponse:
        details = []
        for item in exc.errors():
            details.append(
                {
                    "loc": [str(part) for part in item.get("loc", ())],
                    "msg": str(item.get("msg") or "invalid value"),
                    "type": str(item.get("type") or "value_error"),
                }
            )
        return JSONResponse(
            status_code=422,
            content=_error_payload(
                error="Request validation failed",
                type_="validation_error",
                code="invalid_request",
                details=details,
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else "HTTP error"
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(error=detail, type_="http_error", code="http_error"),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(_request: Request, exc: Exception) -> JSONResponse:
        _log.exception("unhandled error type=%s", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content=_error_payload(
                error="Internal server error",
                type_="internal_error",
                code="internal_error",
            ),
        )
