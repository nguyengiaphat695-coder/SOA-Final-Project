"""Customer API: cart (UC09), checkout preview + place order (UC10/UC11), my orders + cancel (UC13/UC14)."""
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import cart as cartmod
from app import orders, payments, saga
from app.database import AsyncSessionLocal, get_db
from app.security import require_customer
from bookstore_shared.auth import Principal
from bookstore_shared.errors import ApiError

router = APIRouter(prefix="/api/v1", tags=["Cart & Orders"])


class AddItem(BaseModel):
    book_id: uuid.UUID
    quantity: int = Field(ge=1, le=99)


class SetQty(BaseModel):
    quantity: int = Field(ge=1, le=99)


class PreviewBody(BaseModel):
    address_id: uuid.UUID
    payment_method: Literal["COD", "VNPAY"] | None = None
    voucher_code: str | None = Field(default=None, max_length=20)


class SeenLine(BaseModel):
    book_id: uuid.UUID
    quantity: int = Field(ge=1, le=99)
    unit_price: int = Field(gt=0)


class Seen(BaseModel):
    lines: list[SeenLine] = Field(min_length=1, max_length=100)
    discount: int = Field(ge=0)
    shipping_fee: int = Field(ge=0)


class OrderBody(BaseModel):
    address_id: uuid.UUID
    address_version: str = Field(min_length=10, max_length=64)
    payment_method: Literal["COD", "VNPAY"]
    voucher_code: str | None = Field(default=None, max_length=20)
    seen: Seen


class CancelBody(BaseModel):
    reason_code: Literal["CHANGED_MIND", "ORDERED_BY_MISTAKE", "CHANGE_ADDRESS", "OTHER"]
    note: str | None = Field(default=None, max_length=300)


# ------------------------------------------------------------------ cart
@router.get("/cart")
async def get_cart(p: Principal = Depends(require_customer), db=Depends(get_db)) -> dict:
    return await cartmod.view(db, p.user_id)


@router.post("/cart/items")
async def add_item(body: AddItem, p: Principal = Depends(require_customer), db=Depends(get_db)) -> dict:
    await cartmod.add(db, p.user_id, str(body.book_id), body.quantity)
    return await cartmod.view(db, p.user_id)


@router.put("/cart/items/{book_id}")
async def set_item(book_id: uuid.UUID, body: SetQty, p: Principal = Depends(require_customer), db=Depends(get_db)) -> dict:
    await cartmod.set_quantity(db, p.user_id, str(book_id), body.quantity)
    return await cartmod.view(db, p.user_id)


@router.delete("/cart/items/{book_id}", status_code=204)
async def remove_item(book_id: uuid.UUID, p: Principal = Depends(require_customer), db=Depends(get_db)) -> Response:
    await cartmod.remove(db, p.user_id, str(book_id))
    return Response(status_code=204)


# ------------------------------------------------------------------ checkout
@router.post("/checkout/preview")
async def preview(body: PreviewBody, p: Principal = Depends(require_customer), db=Depends(get_db)) -> dict:
    return await saga.preview(db, p.user_id, body.address_id, body.voucher_code)


@router.post("/orders")
async def place_order(body: OrderBody, request: Request, p: Principal = Depends(require_customer),
                      idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
                      x_test_fault: str | None = Header(default=None, alias="X-Test-Fault")) -> JSONResponse:
    if not idempotency_key or not 8 <= len(idempotency_key) <= 128:
        raise ApiError(422, "IDEMPOTENCY_KEY_REQUIRED", "Thiếu header Idempotency-Key (8–128 ký tự)")
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "0.0.0.0")
    status, result = await saga.create_order(AsyncSessionLocal, p.user_id, body.model_dump(mode="json"), idempotency_key, ip, x_test_fault)
    return JSONResponse(status_code=status, content=result)


# ------------------------------------------------------------------ my orders
@router.get("/orders")
async def my_orders(status: str | None = Query(default=None, max_length=20), page: int = Query(default=1, ge=1),
                    size: int = Query(default=20, ge=1, le=50), p: Principal = Depends(require_customer), db=Depends(get_db)) -> dict:
    return await orders.list_orders(db, user_id=p.user_id, status=status, page=page, size=size)


@router.get("/orders/{order_id}")
async def my_order(order_id: uuid.UUID, p: Principal = Depends(require_customer), db=Depends(get_db)) -> dict:
    return await orders.detail(db, order_id, owner=p.user_id)


@router.post("/orders/{order_id}/cancel")
async def cancel(order_id: uuid.UUID, body: CancelBody, p: Principal = Depends(require_customer), db=Depends(get_db)) -> dict:
    return await orders.cancel(db, order_id, actor_type="CUSTOMER", actor_id=p.user_id, reason_code=body.reason_code, note=body.note,
                               owner=p.user_id)


@router.post("/orders/{order_id}/payments")
async def retry_payment(order_id: uuid.UUID, request: Request, p: Principal = Depends(require_customer), db=Depends(get_db),
                        key: str = Header(alias="Idempotency-Key", min_length=8, max_length=128)) -> JSONResponse:
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "127.0.0.1")
    status, body = await payments.retry(db, order_id, p.user_id, key, ip)
    return JSONResponse(status_code=status, content=body, headers={"Cache-Control": "no-store"})
