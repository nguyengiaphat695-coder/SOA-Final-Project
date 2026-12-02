from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

ShipmentState = Literal["READY_TO_SHIP", "PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED",
                        "DELIVERY_FAILED", "RETURNING", "RETURNED", "CANCELLED"]


class HealthView(BaseModel):
    status: str
    service: str
    database: str


class ShipmentUpdate(BaseModel):
    status: Literal["IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED", "DELIVERY_FAILED"]
    location: str | None = Field(default=None, max_length=150)
    failure_reason: Literal["UNREACHABLE", "ABSENT", "WRONG_ADDRESS", "REFUSED"] | None = None
    delivery_attempt_no: int | None = Field(default=None, ge=1, le=3, strict=True)

    @model_validator(mode="after")
    def validate_state_fields(self):
        if (self.status == "DELIVERY_FAILED") != (self.failure_reason is not None):
            raise ValueError("Cần lý do riêng cho giao hàng thất bại")
        if self.delivery_attempt_no is not None and self.status not in {"DELIVERY_FAILED", "OUT_FOR_DELIVERY"}:
            raise ValueError("Chỉ gửi số lần giao khi bắt đầu hoặc giao thất bại")
        return self


class Recipient(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str = Field(min_length=1, max_length=20)


class Address(BaseModel):
    province: str = Field(min_length=2, max_length=100)
    ward: str | None = Field(default=None, max_length=120)
    street_address: str = Field(min_length=1, max_length=255)


class InternalShipmentCreateBody(BaseModel):
    order_id: UUID
    order_code: str = Field(min_length=3, max_length=32)
    user_id: UUID
    recipient: Recipient
    address: Address
    fee: int = Field(ge=0, strict=True)
    items_count: int = Field(ge=1, strict=True)