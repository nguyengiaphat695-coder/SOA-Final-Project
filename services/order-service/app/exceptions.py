import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from bookstore_shared.errors import ApiError, error_body, safe_validation_errors


class AppException(Exception):
    def __init__(self, status_code: int, code: str, message: str, details: Any = None) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        super().__init__(message)


def register_exception_handlers(app: FastAPI) -> None:
    """Uniform error body (bookstore_shared.errors): {"error": {...}, "request_id": ..., "detail": ...}.
    `detail` is kept for the baseline frontend during the transition."""

    @app.exception_handler(AppException)
    async def app_exception_handler(_: Request, exc: AppException) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=error_body(exc.code, exc.message, exc.details))

    @app.exception_handler(ApiError)
    async def api_error_handler(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=error_body(exc.code, exc.message, exc.details))

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        details = safe_validation_errors(exc.errors())
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            content=error_body("VALIDATION_ERROR", "Dữ liệu đầu vào không hợp lệ", details, details))

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=error_body(f"HTTP_{exc.status_code}", str(exc.detail), None, exc.detail))

    @app.exception_handler(SQLAlchemyError)
    async def sqlalchemy_exception_handler(_: Request, exc: SQLAlchemyError) -> JSONResponse:
        # Log the cause without the statement parameters (they may hold personal data): class, SQLSTATE, first line only.
        orig = getattr(exc, "orig", None)
        first = (str(orig) if orig is not None else type(exc).__name__).splitlines()[0][:200]
        logging.getLogger("bookstore.order.db").error("database error %s sqlstate=%s: %s", type(exc).__name__,
                                                      getattr(orig, "sqlstate", None), first)
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            content=error_body("DATABASE_UNAVAILABLE", "Cơ sở dữ liệu tạm thời gián đoạn, vui lòng thử lại sau",
                                               None, "Cơ sở dữ liệu tạm thời gián đoạn"))
