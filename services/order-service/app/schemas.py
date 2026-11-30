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


class CartAddItemBody(BaseModel):
    book_id: uuid.UUID
    quantity: int = Field(ge=1)


class CartUpdateItemBody(BaseModel):
    quantity: int = Field(ge=1)


class CartItemView(BaseModel):
    book_id: uuid.UUID
    title: str
    cover_url: str
    unit_price: int
    stock_quantity: int
    quantity: int
    line_total: int


class CartView(BaseModel):
    items: list[CartItemView]
    total_items: int
    subtotal: int


class ShippingAddressInput(BaseModel):
    recipient_name: str = Field(min_length=2, max_length=120)
    recipient_phone: str = Field(min_length=9, max_length=20)
    province: str = Field(min_length=2, max_length=100)
    district: str = Field(min_length=2, max_length=100)
    ward: str = Field(min_length=2, max_length=100)
    street_address: str = Field(min_length=3, max_length=255)


class OrderCreateBody(BaseModel):
    shipping_address: ShippingAddressInput
    payment_method: Literal["VNPAY", "COD"]


class OrderItemView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    book_id: uuid.UUID
    book_title_snapshot: str
    book_isbn_snapshot: str
    book_cover_snapshot: str | None
    unit_price: int
    quantity: int
    line_total: int


class OrderDetailView(BaseModel):
    id: uuid.UUID
    order_code: str
    user_id: uuid.UUID
    status: str
    payment_method: str
    payment_status: str
    subtotal: int
    shipping_fee: int
    total_amount: int
    shipping_address: ShippingAddressInput
    items: list[OrderItemView]
    payment_url: str | None = None
    tracking_code: str | None = None
    cancel_reason: str | None = None
    created_at: datetime


class OrderListView(BaseModel):
    items: list[OrderDetailView]
    total: int
    page: int
    page_size: int
    total_pages: int


class CancelOrderBody(BaseModel):
    reason: str = Field(min_length=2, max_length=500)


class OrderStatusBody(BaseModel):
    status: Literal["CONFIRMED", "PROCESSING", "CANCELLED"]
    reason: str | None = Field(default=None, max_length=500)


class InternalPaymentResultBody(BaseModel):
    status: Literal["PAID", "FAILED"]


class InternalDeliveryResultBody(BaseModel):
    status: Literal["PROCESSING", "SHIPPING", "DELIVERED", "RETURNED"]
