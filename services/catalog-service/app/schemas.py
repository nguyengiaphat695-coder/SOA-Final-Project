import datetime as dt
import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.utils import normalize_isbn

CURRENT_YEAR = dt.date.today().year


class HealthView(BaseModel):
    status: str
    service: str
    database: str


class BookBody(BaseModel):
    """UC17. Stock is NOT part of the book (BR-CAT-15): it only changes through inventory movements."""
    isbn: str = Field(min_length=10, max_length=20)
    title: str = Field(min_length=1, max_length=255)
    author_ids: list[uuid.UUID] = Field(min_length=1, max_length=10)
    translator_ids: list[uuid.UUID] = Field(default_factory=list, max_length=5)
    category_id: uuid.UUID
    publisher_id: uuid.UUID
    publish_year: int
    pages: int = Field(ge=1, le=20000)
    weight_grams: int = Field(default=300, ge=1, le=20000)
    original_price: int = Field(gt=0, le=100_000_000)
    sale_price: int = Field(gt=0, le=100_000_000)
    cover_url: str = Field(min_length=1, max_length=500)
    description: str | None = Field(default=None, max_length=10000)
    low_stock_threshold: int = Field(default=5, ge=0, le=100000)
    is_featured: bool = False

    @field_validator("publish_year")
    @classmethod
    def _year(cls, v: int) -> int:
        if not 1900 <= v <= CURRENT_YEAR + 1:
            raise ValueError(f"Năm xuất bản từ 1900 đến {CURRENT_YEAR + 1}")
        return v

    @model_validator(mode="after")
    def _rules(self):
        if self.sale_price > self.original_price:
            raise ValueError("Giá bán không được lớn hơn giá bìa")
        if len(set(self.author_ids)) != len(self.author_ids) or len(set(self.translator_ids)) != len(self.translator_ids):
            raise ValueError("Một người chỉ xuất hiện một lần trong mỗi vai trò")
        return self

    def isbn13(self) -> str | None:
        return normalize_isbn(self.isbn)


class BookStatusBody(BaseModel):
    is_active: bool | None = None
    is_featured: bool | None = None


class CategoryBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=2000)


class PublisherBody(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    country: str = Field(default="Việt Nam", min_length=1, max_length=80)


class AuthorBody(BaseModel):
    display_name: str = Field(min_length=1, max_length=150)
    disambiguation: str | None = Field(default=None, max_length=150)


class ReceiptBody(BaseModel):
    book_id: uuid.UUID
    quantity: int = Field(gt=0, le=100000)
    document_no: str = Field(min_length=1, max_length=50)
    note: str | None = Field(default=None, max_length=255)

    @field_validator("document_no")
    @classmethod
    def _doc(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Bắt buộc có số chứng từ")
        return v


class AdjustmentBody(BaseModel):
    book_id: uuid.UUID
    change: int = Field(ge=-100000, le=100000)
    reason_code: Literal["DAMAGED", "LOST", "CORRECTION"]       # STOCKTAKE only through the stocktake endpoint
    note: str = Field(min_length=1, max_length=255)

    @field_validator("change")
    @classmethod
    def _nonzero(cls, v: int) -> int:
        if v == 0:
            raise ValueError("Số điều chỉnh phải khác 0")
        return v

    @field_validator("note")
    @classmethod
    def _note(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Bắt buộc có ghi chú")
        return v.strip()


class StocktakeBody(BaseModel):
    book_id: uuid.UUID
    counted_on_hand: int = Field(ge=0, le=1_000_000)
    note: str = Field(min_length=1, max_length=200)


class LookupBody(BaseModel):
    book_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)


class ReservationLine(BaseModel):
    book_id: uuid.UUID
    quantity: int = Field(ge=1, le=99)


class ReserveBody(BaseModel):
    order_id: uuid.UUID
    items: list[ReservationLine] = Field(min_length=1, max_length=100)


class ReleaseBody(BaseModel):
    reason: str = Field(default="UNSPECIFIED", min_length=1, max_length=30)


class DeliveredBody(BaseModel):
    delivered_at: dt.datetime


class ReturnLine(BaseModel):
    book_id: uuid.UUID
    restock_qty: int = Field(ge=0, le=99)
    write_off_qty: int = Field(ge=0, le=99)


class ReturnInspectionBody(BaseModel):
    lines: list[ReturnLine] = Field(min_length=1, max_length=100)


# ---- transitional contract used by the baseline Order service until P6-04 (order_code based)
class LegacyBatchBody(BaseModel):
    book_ids: list[uuid.UUID] = Field(max_length=200)


class LegacyLine(BaseModel):
    book_id: uuid.UUID
    quantity: int = Field(ge=1, le=99)


class LegacyInventoryBody(BaseModel):
    order_code: str = Field(min_length=3, max_length=80)
    items: list[LegacyLine] = Field(default_factory=list, max_length=100)
