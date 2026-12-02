from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, status
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import AsyncSessionLocal, get_db
from app.exceptions import register_exception_handlers
from app.routers import admin, internal, public, reviews
from app.schemas import HealthView
from app.seed import seed_catalog_data
from bookstore_shared.request_context import AccessLogMiddleware, RequestIdMiddleware, configure_logging

settings = get_settings()
configure_logging("catalog-service")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Schema is owned by Alembic (app/migrate.py runs before uvicorn); the service never creates tables itself.
    async with AsyncSessionLocal() as session:
        await seed_catalog_data(session, curated=settings.catalog_demo_profile)
    try:
        yield
    finally:
        await reviews.order_client.aclose()


app = FastAPI(title="BookStore3P Catalog & Inventory Service", version="2.0.0", openapi_url="/openapi/catalog.json",
              docs_url="/docs", redoc_url="/redoc", lifespan=lifespan)
app.add_middleware(AccessLogMiddleware)
app.add_middleware(RequestIdMiddleware)
register_exception_handlers(app)
app.include_router(public.router)
app.include_router(admin.router)
app.include_router(internal.router)
app.include_router(reviews.router)
app.include_router(reviews.admin_router)
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)


@app.get("/openapi.json", include_in_schema=False)
async def fallback_openapi() -> dict:
    return app.openapi()


@app.get("/health", response_model=HealthView, tags=["System"])
async def health_check(db: AsyncSession = Depends(get_db)) -> JSONResponse:
    try:
        await db.execute(text("SELECT 1"))
        return JSONResponse(status_code=status.HTTP_200_OK, content={"status": "ok", "service": settings.service_name, "database": "connected"})
    except Exception:
        return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            content={"status": "error", "service": settings.service_name, "database": "error"})
