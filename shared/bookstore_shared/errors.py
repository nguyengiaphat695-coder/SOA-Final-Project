"""Uniform API error format (API_SPECIFICATION.md section 1):

    {"error": {"code": "CHECKOUT_CHANGED", "message": "...", "details": {...}}, "request_id": "..."}

`detail` is also emitted while the baseline frontend still reads it (transition only).
"""
from typing import Any

from .request_context import get_request_id


class ApiError(Exception):
    def __init__(self, status_code: int, code: str, message: str, details: Any = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


def error_body(code: str, message: str, details: Any = None, legacy_detail: Any = None) -> dict:
    body = {"error": {"code": code, "message": message, "details": details}, "request_id": get_request_id()}
    body["detail"] = message if legacy_detail is None else legacy_detail
    return body


def safe_validation_errors(errors: list) -> list[dict]:
    """Validation details without `input` (it would echo passwords/tokens back) and without `ctx` (exception objects
    that are not JSON serialisable)."""
    return [{"loc": list(e.get("loc", ())), "msg": e.get("msg", ""), "type": e.get("type", "")} for e in errors]


def install_error_handlers(app) -> None:
    """For new services; baseline services keep their own handlers but build bodies with error_body()."""
    from fastapi import HTTPException, Request
    from fastapi.exceptions import RequestValidationError
    from fastapi.responses import JSONResponse

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError):
        return JSONResponse(status_code=exc.status_code, content=error_body(exc.code, exc.message, exc.details))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        details = safe_validation_errors(exc.errors())
        return JSONResponse(status_code=422, content=error_body("VALIDATION_ERROR", "Dữ liệu đầu vào không hợp lệ", details, details))

    @app.exception_handler(HTTPException)
    async def _http(_: Request, exc: HTTPException):
        return JSONResponse(status_code=exc.status_code, content=error_body(f"HTTP_{exc.status_code}", str(exc.detail)))
