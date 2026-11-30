import uuid
from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class HealthView(BaseModel):
    status: str
    service: str
    database: str


class MessageView(BaseModel):
    message: str


class ShippingCalculateBody(BaseModel):
    province: str = Field(min_length=2, max_length=100)
    item_count: int = Field(ge=1)
    subtotal: int = Field(ge=0)


class ShippingCalculateView(BaseModel):
    zone: str
    shipping_fee: int
    is_free_shipping: bool
    estimated_days: str


class TrackingEventView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    location: str | None
    description: str
    created_by: str
    created_at: datetime


class ShipmentView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tracking_code: str
    order_id: uuid.UUID
    order_code: str
    user_id: uuid.UUID
    carrier_name: str
    recipient_name: str
    recipient_phone: str
    province: str
    full_address: str
    zone: str
    shipping_fee: int
    status: str
    estimated_delivery_date: date | None
    delivered_at: datetime | None
    created_at: datetime
    updated_at: datetime
    tracking_events: list[TrackingEventView]


class ShipmentListView(BaseModel):
    items: list[ShipmentView]
    total: int
    page: int
    page_size: int
    total_pages: int


class ShipmentStatusBody(BaseModel):
    status: Literal["PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED", "RETURNED"]
    location: str | None = Field(default=None, max_length=150)
    description: str = Field(min_length=2, max_length=255)


class InternalShipmentCreateBody(BaseModel):
    order_id: uuid.UUID
    order_code: str = Field(min_length=3, max_length=32)
    user_id: uuid.UUID
    recipient_name: str = Field(min_length=2, max_length=120)
    recipient_phone: str = Field(min_length=9, max_length=20)
    province: str = Field(min_length=2, max_length=100)
    full_address: str = Field(min_length=5, max_length=500)
    item_count: int = Field(ge=1)
    subtotal: int = Field(ge=0)
    shipping_fee: int = Field(ge=0)
