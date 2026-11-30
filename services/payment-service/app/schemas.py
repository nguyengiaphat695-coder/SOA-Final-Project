import uuid
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class HealthView(BaseModel):
    status: str
    service: str
    database: str


class MessageView(BaseModel):
    message: str


class PaymentView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    txn_ref: str
    order_id: uuid.UUID
    order_code: str
    user_id: uuid.UUID
    method: str
    amount: int
    status: str
    vnp_transaction_no: str | None
    vnp_bank_code: str | None
    vnp_response_code: str | None
    payment_url: str | None
    paid_at: datetime | None
    created_at: datetime


class PaymentListView(BaseModel):
    items: list[PaymentView]
    total: int
    page: int
    page_size: int
    total_pages: int


class InternalPaymentCreateBody(BaseModel):
    order_id: uuid.UUID
    order_code: str = Field(min_length=3, max_length=32)
    user_id: uuid.UUID
    method: Literal["VNPAY", "COD"]
    amount: int = Field(gt=0)
    idempotency_key: str = Field(min_length=8, max_length=128)
    client_ip: str = Field(default="127.0.0.1", max_length=64)


class InternalPaymentCreateView(BaseModel):
    id: uuid.UUID
    txn_ref: str
    order_id: uuid.UUID
    method: str
    amount: int
    status: str
    payment_url: str | None


class VNPayReturnView(BaseModel):
    payment_id: uuid.UUID
    txn_ref: str
    order_id: uuid.UUID
    order_code: str
    amount: int
    status: str
    vnp_response_code: str | None
    vnp_transaction_no: str | None
    message: str


class VNPayIPNResponse(BaseModel):
    RspCode: str
    Message: str
