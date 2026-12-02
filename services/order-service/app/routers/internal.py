from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import text

from app import fulfillment, payments
from app.config import get_settings
from app.database import get_db
from bookstore_shared.internal_auth import require_internal_caller

payment_caller = require_internal_caller("payment-service", token_getter=lambda: get_settings().internal_service_token)
shipping_caller = require_internal_caller("shipping-service", token_getter=lambda: get_settings().internal_service_token)
catalog_caller = require_internal_caller("catalog-service", token_getter=lambda: get_settings().internal_service_token)
router = APIRouter(prefix="/internal/orders")


@router.get("/review-eligibility", dependencies=[Depends(catalog_caller)])
async def review_eligibility(user_id: UUID, book_id: UUID, db=Depends(get_db)):
    order_id = (await db.execute(text("""
        SELECT o.id FROM orders o
        JOIN order_items i ON i.order_id=o.id AND i.book_id=:book
        WHERE o.user_id=:owner AND o.status='DELIVERED'
        ORDER BY o.delivered_at DESC,o.id LIMIT 1
    """), {"owner": user_id, "book": book_id})).scalar_one_or_none()
    return {"eligible": True, "order_id": order_id} if order_id else {"eligible": False}


class PaymentEvent(BaseModel):
    order_id: UUID | None = None
    type: Literal["ATTEMPT_PAID", "ATTEMPT_FAILED", "ATTEMPT_EXPIRED", "ATTEMPT_UNCERTAIN", "REFUND_COMPLETED"]
    attempt_id: UUID
    amount: int = Field(ge=5000, strict=True)
    evidence: Literal["IPN", "QUERYDR", "ADMIN"]
    occurred_at: AwareDatetime
    refund_id: UUID | None = None


@router.post("/{order_id}/payment-events", dependencies=[Depends(payment_caller)])
async def payment_event(order_id: UUID, body: PaymentEvent, db=Depends(get_db)):
    return await payments.receive(db, order_id, body)


class Handover(BaseModel):
    shipment_id: UUID


class ShippingEvent(BaseModel):
    type: Literal["DELIVERED", "RETURNING"]
    occurred_at: AwareDatetime


@router.post("/{order_id}/handover", dependencies=[Depends(shipping_caller)])
async def handover(order_id: UUID, body: Handover, db=Depends(get_db)):
    return await fulfillment.handover(db, order_id)


@router.post("/{order_id}/shipping-events", dependencies=[Depends(shipping_caller)])
async def shipping_event(order_id: UUID, body: ShippingEvent, db=Depends(get_db)):
    return await fulfillment.shipping_event(db, order_id, body)
