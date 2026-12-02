"""Correlation id (X-Request-ID) for every request, log line and outgoing internal call.

The Gateway sets X-Request-ID (or forwards a well-formed one from the client); services accept it,
generate one when it is missing or malformed, echo it in the response and attach it to logs and
internal calls. Only [A-Za-z0-9._-]{8,64} is accepted so the header cannot inject log content.
"""
import contextvars
import json
import logging
import re
import sys
import uuid

HEADER = "X-Request-ID"
_VALID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_request_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)


def new_request_id() -> str:
    return uuid.uuid4().hex


def accept_request_id(value: str | None) -> str:
    return value if value and _VALID.match(value) else new_request_id()


def get_request_id() -> str | None:
    return _request_id.get()


def set_request_id(value: str | None) -> contextvars.Token:
    return _request_id.set(value)


def reset_request_id(token: contextvars.Token) -> None:
    _request_id.reset(token)


class RequestIdMiddleware:
    """Pure ASGI middleware (works for streaming responses and does not buffer bodies)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        incoming = None
        for name, value in scope.get("headers", []):
            if name == b"x-request-id":
                incoming = value.decode("latin-1")
                break
        rid = accept_request_id(incoming)
        token = set_request_id(rid)

        async def send_with_header(message):
            if message["type"] == "http.response.start":
                headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != b"x-request-id"]
                headers.append((b"x-request-id", rid.encode("latin-1")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_header)
        finally:
            reset_request_id(token)


class AccessLogMiddleware:
    """One JSON access line per request: method, path WITHOUT query string, status, duration, request id.
    Replaces uvicorn's access log, which prints the query string (tokens, VNPay parameters). Add it BEFORE
    RequestIdMiddleware with add_middleware so the request id is already set when the line is written."""

    def __init__(self, app, logger_name: str = "bookstore.access"):
        self.app = app
        self.log = logging.getLogger(logger_name)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        import time
        started, status = time.perf_counter(), {"code": 500}

        async def capture(message):
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, capture)
        finally:
            if scope.get("path") not in ("/health", "/metrics"):
                route = getattr(scope.get("route"), "path", None) or "[unmatched]"
                self.log.info("%s %s %s %.1fms", scope.get("method"), route, status["code"],
                              (time.perf_counter() - started) * 1000)


class RequestIdLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id() or "-"
        return True


class JsonFormatter(logging.Formatter):
    """One JSON object per line. Never pass tokens, passwords, links with tokens or full addresses to log calls."""

    def __init__(self, service: str):
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        data = {"time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"), "level": record.levelname, "service": self.service,
                "logger": record.name, "request_id": getattr(record, "request_id", "-"), "message": record.getMessage()}
        if record.exc_info:
            data["exception"] = self.formatException(record.exc_info)
        return json.dumps(data, ensure_ascii=False)


def configure_logging(service: str, level: int = logging.INFO) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(service))
    handler.addFilter(RequestIdLogFilter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    # httpx logs every outgoing request line (full URL incl. query) at INFO; outgoing calls are already logged by the
    # receiver's access log, and a URL must never be able to carry a secret into our logs.
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
