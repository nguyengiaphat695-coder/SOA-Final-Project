"""Shipping quote (P6-04): S3 `POST /internal/shipping-quotes` for the Order Saga and the public estimate
`GET /api/v1/shipping/quote`. Read-only, computed from configuration (app/pricing.py); the rest of Shipping is P6-06."""
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.config import get_settings
from app.pricing import quote
from bookstore_shared.errors import ApiError
from bookstore_shared.internal_auth import require_internal_caller

router = APIRouter(tags=["Shipping quote"])
order_only = require_internal_caller("order-service", token_getter=lambda: get_settings().internal_service_token)


class QuoteBody(BaseModel):
    province: str = Field(min_length=2, max_length=100)
    item_count: int = Field(ge=1, le=10_000)
    subtotal_after_discount: int = Field(ge=0, le=10_000_000_000)


def _quote_or_422(province: str, item_count: int, subtotal: int) -> dict:
    q = quote(province, item_count, subtotal)
    if q is None:
        raise ApiError(422, "PROVINCE_UNKNOWN", "Tỉnh/thành không thuộc 34 đơn vị hành chính hiện hành; cần cập nhật địa chỉ")
    return q


@router.post("/internal/shipping-quotes", include_in_schema=False)
async def internal_quote(body: QuoteBody, _: str = Depends(order_only)) -> dict:
    return _quote_or_422(body.province, body.item_count, body.subtotal_after_discount)


@router.get("/api/v1/shipping/quote")
async def public_quote(province: str = Query(min_length=2, max_length=100), item_count: int = Query(ge=1, le=10_000),
                       subtotal_after_discount: int = Query(ge=0, le=10_000_000_000)) -> dict:
    """Display estimate only; the official fee is computed again by the Saga (BR-SHP-01)."""
    return _quote_or_422(province, item_count, subtotal_after_discount)
