import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, model_validator


class HealthView(BaseModel):
    status: str
    service: str
    database: str


class MessageView(BaseModel):
    message: str


class CategoryBody(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str | None = None


class CategoryView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    description: str | None


class PublisherBody(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    country: str = Field(default="Việt Nam", min_length=2, max_length=80)


class PublisherView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    country: str


class BookCreateBody(BaseModel):
    isbn: str = Field(min_length=10, max_length=20)
    title: str = Field(min_length=2, max_length=255)
    author: str = Field(min_length=2, max_length=150)
    category_id: uuid.UUID
    publisher_id: uuid.UUID
    publish_year: int = Field(ge=1900, le=2100)
    pages: int = Field(ge=1)
    weight_grams: int = Field(default=300, ge=1)
    original_price: int = Field(ge=0)
    sale_price: int = Field(ge=0)
    stock_quantity: int = Field(ge=0)
    cover_url: str = Field(min_length=1, max_length=500)
    description: str | None = None
    is_featured: bool = False

    @model_validator(mode="after")
    def validate_prices(self) -> "BookCreateBody":
        if self.sale_price > self.original_price:
            raise ValueError("Giá bán không được lớn hơn giá bìa gốc")
        return self


class BookUpdateBody(BaseModel):
    isbn: str | None = Field(default=None, min_length=10, max_length=20)
    title: str | None = Field(default=None, min_length=2, max_length=255)
    author: str | None = Field(default=None, min_length=2, max_length=150)
    category_id: uuid.UUID | None = None
    publisher_id: uuid.UUID | None = None
    publish_year: int | None = Field(default=None, ge=1900, le=2100)
    pages: int | None = Field(default=None, ge=1)
    weight_grams: int | None = Field(default=None, ge=1)
    original_price: int | None = Field(default=None, ge=0)
    sale_price: int | None = Field(default=None, ge=0)
    stock_quantity: int | None = Field(default=None, ge=0)
    cover_url: str | None = Field(default=None, min_length=1, max_length=500)
    description: str | None = None
    is_featured: bool | None = None
    is_active: bool | None = None


class BookView(BaseModel):
    id: uuid.UUID
    isbn: str
    title: str
    slug: str
    author: str
    category_id: uuid.UUID
    category_name: str
    publisher_id: uuid.UUID
    publisher_name: str
    publish_year: int
    pages: int
    weight_grams: int
    original_price: int
    sale_price: int
    discount_percent: int
    stock_quantity: int
    cover_url: str
    description: str | None
    is_featured: bool
    is_active: bool
    created_at: datetime


class BookListView(BaseModel):
    items: list[BookView]
    total: int
    page: int
    page_size: int
    total_pages: int


class InventoryAdjustBody(BaseModel):
    stock_quantity: int | None = Field(default=None, ge=0)
    delta: int | None = None
    reason: str | None = Field(default=None, max_length=80)

    @model_validator(mode="after")
    def validate_adjustment(self) -> "InventoryAdjustBody":
        if self.stock_quantity is None and self.delta is None:
            raise ValueError("Phải cung cấp stock_quantity hoặc delta")
        if self.stock_quantity is not None and self.delta is not None:
            raise ValueError("Chỉ cung cấp stock_quantity hoặc delta")
        return self


class BookBatchBody(BaseModel):
    book_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)


class BookSnapshotView(BaseModel):
    id: uuid.UUID
    isbn: str
    title: str
    slug: str
    author: str
    original_price: int
    sale_price: int
    stock_quantity: int
    cover_url: str
    is_active: bool


class InventoryItemReq(BaseModel):
    book_id: uuid.UUID
    quantity: int = Field(ge=1)


class InventoryOrderBody(BaseModel):
    order_code: str = Field(min_length=3, max_length=80)
    items: list[InventoryItemReq] = Field(min_length=1)


class ReservedBookItem(BaseModel):
    book_id: uuid.UUID
    title: str
    isbn: str
    cover_url: str
    unit_price: int
    quantity: int
    line_total: int


class InventoryReserveView(BaseModel):
    order_code: str
    subtotal: int
    total_quantity: int
    items: list[ReservedBookItem]
