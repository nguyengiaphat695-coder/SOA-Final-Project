import asyncio
import os
from contextlib import asynccontextmanager, suppress

from fastapi import Depends, FastAPI, status
from fastapi.responses import JSONResponse
from prometheus_client import Gauge
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import get_settings
from bookstore_shared.request_context import AccessLogMiddleware, RequestIdMiddleware, configure_logging
from app.database import engine, get_db
from app.attempts import ROUTES
from app import reconcile
from app.exceptions import register_exception_handlers
from app.routers import admin, fulfillment, internal, payments
from app.schemas import HealthView
from bookstore_shared.http_client import InternalClient
from bookstore_shared.outbox import HttpEventSender, OutboxWorker, refresh_backlog_metrics

settings = get_settings()
configure_logging("payment-service")
ATTEMPTS = Gauge("payment_attempt_status", "Payment attempts by current status", ["status"])
OPEN_REFUNDS = Gauge("payment_refunds_requested", "Simulated refunds in REQUESTED status")
OPEN_COD = Gauge("payment_cod_unsettled", "Collected COD records awaiting settlement")


async def _metrics_loop(stop: asyncio.Event) -> None:
    while not stop.is_set():
        with suppress(Exception):
            await refresh_backlog_metrics(engine, ("order",))
            async with engine.connect() as conn:
                counts = dict((await conn.execute(text("SELECT status, count(*) FROM payment_attempts GROUP BY status"))).all())
                totals = (await conn.execute(text("""
                    SELECT (SELECT count(*) FROM refunds WHERE status='REQUESTED'),
                           (SELECT count(*) FROM cod_records WHERE status='COLLECTED')
                """))).one()
            for state in ("PENDING", "UNCERTAIN", "PAID", "FAILED", "EXPIRED", "REFUND_PENDING", "REFUNDED"):
                ATTEMPTS.labels(state).set(counts.get(state, 0))
            OPEN_REFUNDS.set(totals[0])
            OPEN_COD.set(totals[1])
        with suppress(asyncio.TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=15)


def _test_crash_after_send(event):
    if event.event_type == "ATTEMPT_PAID" and event.attempts == 1 and event.request_id == "test-payment-outbox-after-send":
        os._exit(3)


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop = asyncio.Event()
    client = InternalClient(settings.service_name, settings.internal_service_token)
    sender = HttpEventSender(client, {"order": settings.order_service_url.rstrip("/")}, ROUTES)
    hooks = {"after_send": _test_crash_after_send} if settings.payment_test_profile else None
    worker = OutboxWorker(engine, sender, destinations=("order",), hooks=hooks)
    tasks = [asyncio.create_task(worker.run_forever(stop)), asyncio.create_task(reconcile.worker_loop(stop)),
             asyncio.create_task(_metrics_loop(stop))]
    try:
        yield
    finally:
        stop.set()
        with suppress(asyncio.TimeoutError):
            await asyncio.wait_for(asyncio.gather(*tasks), timeout=12)
        await client.aclose()
        await engine.dispose()


app = FastAPI(
    title="BookStore3P Payment Service",
    version="1.0.0",
    openapi_url="/openapi/payment.json",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(AccessLogMiddleware)
app.add_middleware(RequestIdMiddleware)
register_exception_handlers(app)
app.include_router(payments.router)
app.include_router(internal.router)
app.include_router(admin.router)
app.include_router(fulfillment.router)

Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)


@app.get("/openapi.json", include_in_schema=False)
async def fallback_openapi() -> dict:
    return app.openapi()


@app.get("/health", response_model=HealthView, tags=["System"])
async def health_check(db: AsyncSession = Depends(get_db)) -> JSONResponse:
    try:
        await db.execute(text("SELECT 1"))
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={"status": "ok", "service": settings.service_name, "database": "connected"},
        )
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "error", "service": settings.service_name, "database": "error"},
        )
