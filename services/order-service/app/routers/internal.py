from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, BaseModel, Field

from app import payments
from app.config import get_settings
from app.database import get_db
from bookstore_shared.internal_auth import require_internal_caller

payment_caller = require_internal_caller("payment-service", token_getter=lambda: get_settings().internal_service_token)
router = APIRouter(prefix="/internal/orders", dependencies=[Depends(payment_caller)])


class PaymentEvent(BaseModel):
    order_id: UUID | None = None
    type: Literal["ATTEMPT_PAID", "ATTEMPT_FAILED", "ATTEMPT_EXPIRED", "ATTEMPT_UNCERTAIN"]
    attempt_id: UUID
    amount: int = Field(ge=5000, strict=True)
    evidence: Literal["IPN", "QUERYDR", "ADMIN"]
    occurred_at: AwareDatetime


@router.post("/{order_id}/payment-events")
async def payment_event(order_id: UUID, body: PaymentEvent, db=Depends(get_db)):
    return await payments.receive(db, order_id, body)
