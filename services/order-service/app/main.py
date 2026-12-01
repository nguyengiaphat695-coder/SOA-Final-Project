from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, status
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from app.config import get_settings
from bookstore_shared.request_context import AccessLogMiddleware, RequestIdMiddleware, configure_logging
from app.database import Base, engine, get_db
from app.exceptions import register_exception_handlers
from app.routers import admin_orders, cart, internal, orders
from app.schemas import HealthView

settings = get_settings()
configure_logging("order-service")


@asynccontextmanager
async def lifespan(_: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield


app = FastAPI(
    title="BookStore3P Cart & Order Service",
    version="1.0.0",
    openapi_url="/openapi/order.json",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(AccessLogMiddleware)
app.add_middleware(RequestIdMiddleware)
register_exception_handlers(app)
app.include_router(cart.router)
app.include_router(admin_orders.router)
app.include_router(orders.router)
app.include_router(internal.router)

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
