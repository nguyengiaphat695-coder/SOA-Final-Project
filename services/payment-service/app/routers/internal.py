from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import AwareDatetime, BaseModel, Field

from app import attempts, consumers, reconcile
from app.database import get_db
from app.security import internal_caller
from bookstore_shared.errors import ApiError

router = APIRouter(prefix="/internal", tags=["Internal Payment"], dependencies=[Depends(internal_caller("order-service"))])


class CreateAttempt(BaseModel):
    order_id: UUID
    order_code: str = Field(min_length=1, max_length=32)
    user_id: UUID
    amount: int = Field(strict=True)
    order_deadline_at: AwareDatetime
    client_ip: str = Field(max_length=100)
    request_key: str = Field(min_length=8, max_length=160)
    order_open: bool = True


class CreateCOD(BaseModel):
    order_id: UUID
    order_code: str = Field(min_length=1, max_length=32)
    user_id: UUID
    amount: int = Field(ge=1, strict=True)


class S5Order(BaseModel):
    order_id: UUID


class CancelCOD(BaseModel):
    reason: str = Field(min_length=1, max_length=50)


class CollectCOD(BaseModel):
    collected_at: AwareDatetime


class RequestRefund(BaseModel):
    attempt_id: UUID
    order_id: UUID
    role: Literal["COUNTED", "EXCESS"]
    reason: Literal["ORDER_CANCELLED", "DELIVERY_FAILED", "LATE_PAYMENT", "DUPLICATE_PAYMENT"]
    requested_by: Literal["CUSTOMER", "ADMIN", "SYSTEM"]
    requested_by_id: UUID | None = None
    note: str | None = Field(default=None, max_length=500)


@router.post("/payment-attempts", status_code=201)
async def create_attempt(body: CreateAttempt, response: Response, db=Depends(get_db)):
    response.status_code, value = await attempts.create(db, body)
    response.headers["Cache-Control"] = "no-store"
    return value


@router.post("/payment-attempts/reconcile")
async def s5(body: S5Order):
    try:
        return await reconcile.s5(body.order_id)
    except TimeoutError as exc:
        raise ApiError(503, "PAYMENT_UNAVAILABLE", "Không đọc được trạng thái thanh toán trong thời hạn") from exc


@router.post("/cod-records", status_code=201)
async def create_cod(body: CreateCOD, response: Response, db=Depends(get_db)):
    response.status_code, value = await consumers.create_cod(db, body)
    return value


@router.post("/cod-records/{order_id}/cancel")
async def cancel_cod(order_id: UUID, body: CancelCOD, db=Depends(get_db)):
    return await consumers.cancel_cod(db, order_id)


@router.post("/cod-records/{order_id}/collected")
async def collect_cod(order_id: UUID, body: CollectCOD, db=Depends(get_db)):
    return await consumers.collect_cod(db, order_id, body.collected_at)


@router.post("/refunds", status_code=201)
async def request_refund(body: RequestRefund, response: Response, db=Depends(get_db)):
    response.status_code, value = await consumers.request_refund(db, body)
    return value
