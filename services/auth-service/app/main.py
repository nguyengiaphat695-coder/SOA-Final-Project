import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import Depends, FastAPI, status
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts import DESTINATION, EV_CANCEL, EV_REQUEST
from app.config import get_settings
from app.database import AsyncSessionLocal, engine, get_db
from app.exceptions import register_exception_handlers
from app.routers import auth, internal, users
from app.schemas import HealthView
from app.seed import seed_auth_data
from bookstore_shared.http_client import InternalClient
from bookstore_shared.outbox import HttpEventSender, OutboxWorker, refresh_backlog_metrics
from bookstore_shared.request_context import AccessLogMiddleware, RequestIdMiddleware, configure_logging

settings = get_settings()
configure_logging("auth-service")
log = logging.getLogger("bookstore.auth")

# A1 (MICROSERVICES_ARCHITECTURE.md 6.2): Auth -> Notification through the transactional outbox.
ROUTES = {
    (DESTINATION, EV_REQUEST): ("POST", "/internal/notifications"),
    (DESTINATION, EV_CANCEL): ("POST", "/internal/notifications/cancel"),
}


async def _metrics_loop(stop: asyncio.Event) -> None:
    while not stop.is_set():
        with suppress(Exception):
            await refresh_backlog_metrics(engine, (DESTINATION,))
        with suppress(asyncio.TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=15)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Schema is owned by Alembic (app/migrate.py runs before uvicorn); the service never creates tables itself.
    async with AsyncSessionLocal() as session:
        await seed_auth_data(session)
    stop = asyncio.Event()
    tasks = []
    client = InternalClient(settings.service_name, settings.internal_service_token)
    if settings.outbox_enabled:
        sender = HttpEventSender(client, {DESTINATION: settings.notification_service_url.rstrip("/")}, ROUTES)
        worker = OutboxWorker(engine, sender, lease_s=settings.outbox_lease_s, batch_size=settings.outbox_batch,
                              send_timeout_s=settings.outbox_send_timeout_s)
        tasks.append(asyncio.create_task(worker.run_forever(stop, idle_sleep_s=settings.outbox_idle_s)))
    tasks.append(asyncio.create_task(_metrics_loop(stop)))
    try:
        yield
    finally:
        stop.set()
        for t in tasks:
            with suppress(Exception):
                await asyncio.wait_for(t, timeout=10)
        await client.aclose()


app = FastAPI(
    title="BookStore3P Auth & User Service",
    version="2.0.0",
    openapi_url="/openapi/auth.json",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(AccessLogMiddleware)
app.add_middleware(RequestIdMiddleware)
register_exception_handlers(app)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(internal.router)

Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)


@app.get("/openapi.json", include_in_schema=False)
async def fallback_openapi() -> dict:
    return app.openapi()


@app.get("/health", response_model=HealthView, tags=["System"])
async def health_check(db: AsyncSession = Depends(get_db)) -> JSONResponse:
    try:
        await db.execute(text("SELECT 1"))
        return JSONResponse(status_code=status.HTTP_200_OK,
                            content={"status": "ok", "service": settings.service_name, "database": "connected"})
    except Exception:
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            content={"status": "error", "service": settings.service_name, "database": "error"})
