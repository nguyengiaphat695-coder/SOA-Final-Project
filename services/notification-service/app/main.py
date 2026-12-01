import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import engine, get_db
from app.routers import admin, internal
from app.worker import SmtpWorker, refresh_status_metrics
from bookstore_shared.errors import install_error_handlers
from bookstore_shared.request_context import AccessLogMiddleware, RequestIdMiddleware, configure_logging

settings = get_settings()
configure_logging("notification-service")
log = logging.getLogger("bookstore.notification")
HEAD_REVISION = "0001_initial"
state = {"worker": None}


async def _metrics_loop(stop: asyncio.Event) -> None:
    while not stop.is_set():
        with suppress(Exception):
            await refresh_status_metrics(engine)
        with suppress(asyncio.TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=15)


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop = asyncio.Event()
    tasks = [asyncio.create_task(_metrics_loop(stop))]
    if settings.worker_enabled:
        state["worker"] = asyncio.create_task(SmtpWorker(engine, settings).run_forever(stop))
        tasks.append(state["worker"])
    log.info("notification-service started; smtp_configured=%s starttls=%s", settings.smtp_configured, settings.smtp_starttls)
    try:
        yield
    finally:
        stop.set()
        for t in tasks:
            with suppress(Exception):
                await asyncio.wait_for(t, timeout=20)


app = FastAPI(title="BookStore3P Notification Service", version="1.0.0", openapi_url="/openapi/notification.json",
              docs_url="/docs", redoc_url="/redoc", lifespan=lifespan)
app.add_middleware(AccessLogMiddleware)
app.add_middleware(RequestIdMiddleware)
install_error_handlers(app)
app.include_router(internal.router)
app.include_router(admin.router)
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)


@app.get("/health", tags=["System"])
async def health(db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Liveness + database reachability (used by the Compose healthcheck)."""
    try:
        await db.execute(text("SELECT 1"))
        return JSONResponse({"status": "ok", "service": settings.service_name, "database": "connected"})
    except Exception:
        return JSONResponse({"status": "error", "service": settings.service_name, "database": "error"}, status_code=503)


@app.get("/ready", tags=["System"])
async def ready(db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Ready = database at the expected Alembic revision and the SMTP worker running. SMTP itself is not required
    (missing SMTP config -> mails SKIPPED, BR-NTF-08), it is reported."""
    checks = {"database": False, "schema": False, "worker": False}
    with suppress(Exception):
        rev = (await db.execute(text("SELECT version_num FROM alembic_version"))).scalar_one_or_none()
        checks["database"] = True
        checks["schema"] = rev == HEAD_REVISION
    w = state["worker"]
    checks["worker"] = (w is not None and not w.done()) or not settings.worker_enabled
    ok = all(checks.values())
    return JSONResponse({"status": "ready" if ok else "not_ready", "checks": checks, "smtp_configured": settings.smtp_configured},
                        status_code=200 if ok else 503)
