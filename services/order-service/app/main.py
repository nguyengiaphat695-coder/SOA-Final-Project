import asyncio
import logging
import os
from contextlib import asynccontextmanager, suppress

from fastapi import Depends, FastAPI, status
from fastapi.responses import JSONResponse
from prometheus_client import Counter, Gauge
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text

from app import clients, events, payments, saga
from app.config import get_settings
from app.database import AsyncSessionLocal, engine, get_db
from app.exceptions import register_exception_handlers
from app.routers import admin, customer, internal
from bookstore_shared.contracts import OUTBOX_SEND
from bookstore_shared.outbox import HttpEventSender, OutboxWorker, refresh_backlog_metrics
from bookstore_shared.request_context import AccessLogMiddleware, RequestIdMiddleware, configure_logging

settings = get_settings()
configure_logging("order-service")
log = logging.getLogger("bookstore.order")
RECOVERED = Counter("order_recovered_creating_total", "CREATING orders failed by the recovery worker (REC-01)")
STALE_CREATING = Gauge("order_stale_creating", "CREATING orders past the REC-01 threshold")
ORDER_STATUS = Gauge("order_status", "Orders by current status", ["status"])
ORDER_STATES = ("CREATING", "PENDING_PAYMENT", "CONFIRMED", "PROCESSING", "SHIPPING",
                "DELIVERED", "CANCELLED", "FAILED", "RETURNING", "RETURNED")


def _test_crash_after_outbox_send(ev) -> None:
    if ev.event_type == "RELEASE_RESERVATION" and ev.attempts == 1 and ev.request_id == "test-order-outbox-after-send":
        log.warning("TEST FAULT: exiting after Outbox HTTP for RELEASE_RESERVATION")
        os._exit(3)


async def _recovery_loop(stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            n = await saga.recover_stale(AsyncSessionLocal)
            if n:
                RECOVERED.inc(n)
                log.warning("REC-01: %s stale CREATING order(s) moved to FAILED with a stock release in the outbox", n)
        except Exception:
            log.exception("recovery cycle failed; retrying")
        with suppress(asyncio.TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=settings.recovery_interval_s)


async def _metrics_loop(stop: asyncio.Event) -> None:
    while not stop.is_set():
        with suppress(Exception):
            await refresh_backlog_metrics(engine, ("catalog", "payment", "shipping", "notification"))
            async with engine.connect() as conn:
                rows = (await conn.execute(text("""
                    SELECT status, count(*),
                           count(*) FILTER (WHERE status='CREATING' AND created_at < now() - make_interval(secs => :threshold))
                    FROM orders GROUP BY status
                """), {"threshold": settings.recovery_threshold_s})).all()
            counts = {state: count for state, count, _ in rows}
            for state in ORDER_STATES:
                ORDER_STATUS.labels(state).set(counts.get(state, 0))
            STALE_CREATING.set(sum(stale for _, _, stale in rows))
        with suppress(asyncio.TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=15)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Schema is owned by Alembic (app/migrate.py runs before uvicorn).
    stop = asyncio.Event()
    s = settings
    base_urls = {"catalog": s.catalog_service_url, "payment": s.payment_service_url, "shipping": s.shipping_service_url,
                 "notification": s.notification_service_url}
    sender = HttpEventSender(clients.client(), {k: v.rstrip("/") for k, v in base_urls.items()}, events.ROUTES, contract=OUTBOX_SEND,
                             terminal_codes=events.TERMINAL_CODES)
    worker = OutboxWorker(engine, sender, lease_s=s.outbox_lease_s, batch_size=s.outbox_batch, send_timeout_s=OUTBOX_SEND.timeout_s,
                          destinations=s.enabled_destinations, deferred_destinations=s.deferred_destinations,
                          hooks={"after_send": _test_crash_after_outbox_send} if s.test_faults_enabled else None)
    tasks = [asyncio.create_task(worker.run_forever(stop, idle_sleep_s=s.outbox_idle_s)), asyncio.create_task(_recovery_loop(stop)),
             asyncio.create_task(_metrics_loop(stop))]
    if s.payment_expiry_enabled:
        tasks.append(asyncio.create_task(payments.expiry_loop(AsyncSessionLocal, stop)))
    log.info("order-service started; outbox destinations enabled=%s deferred=%s vnpay_checkout_enabled=%s",
             s.enabled_destinations, sorted(s.deferred_destinations), s.vnpay_checkout_enabled)
    try:
        yield
    finally:
        stop.set()
        for t in tasks:
            with suppress(Exception):
                await asyncio.wait_for(t, timeout=10)
        await clients.close()


app = FastAPI(title="BookStore3P Cart & Order Service", version="2.0.0", openapi_url="/openapi/order.json", docs_url="/docs",
              redoc_url="/redoc", lifespan=lifespan)
app.add_middleware(AccessLogMiddleware)
app.add_middleware(RequestIdMiddleware)
register_exception_handlers(app)
app.include_router(customer.router)
app.include_router(admin.router)
app.include_router(internal.router)
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)


@app.get("/openapi.json", include_in_schema=False)
async def fallback_openapi() -> dict:
    return app.openapi()


@app.get("/health", tags=["System"])
async def health_check(db=Depends(get_db)) -> JSONResponse:
    try:
        await db.execute(text("SELECT 1"))
        return JSONResponse(status_code=status.HTTP_200_OK, content={"status": "ok", "service": settings.service_name, "database": "connected"})
    except Exception:
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            content={"status": "error", "service": settings.service_name, "database": "error"})
