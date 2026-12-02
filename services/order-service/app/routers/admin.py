"""Admin API: orders (UC21 part of P6-04, UC28 summary) and vouchers (UC27). Role checked in the backend."""
import datetime as dt
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app import fulfillment, orders
from app.database import get_db
from app.security import require_admin
from app.vouchers import COLUMNS as VOUCHER_COLUMNS
from bookstore_shared.auth import Principal
from bookstore_shared.errors import ApiError
from bookstore_shared.reporting import report_period

router = APIRouter(prefix="/api/v1/admin", tags=["Admin Orders & Vouchers"])


class AdminCancel(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class ReturnLine(BaseModel):
    book_id: uuid.UUID
    restock_qty: int = Field(ge=0, le=99, strict=True)
    write_off_qty: int = Field(ge=0, le=99, strict=True)


class ReturnInspection(BaseModel):
    lines: list[ReturnLine] = Field(min_length=1, max_length=100)


@router.post("/orders/{order_id}/return-inspection")
async def return_inspection(order_id: uuid.UUID, body: ReturnInspection, admin: Principal = Depends(require_admin),
                            db=Depends(get_db)):
    return await fulfillment.inspect_return(db, order_id, body.lines, admin.user_id)


@router.get("/orders/summary")
async def summary(_: Principal = Depends(require_admin), db=Depends(get_db), period=Depends(report_period)) -> dict:
    return await orders.summary(db, period)


@router.get("/orders")
async def admin_orders(status: str | None = Query(default=None, max_length=20), queue: Literal["to_pack", "failed", "returning"] | None = None,
                       q: str | None = Query(default=None, max_length=40), page: int = Query(default=1, ge=1),
                       size: int = Query(default=20, ge=1, le=100), _: Principal = Depends(require_admin), db=Depends(get_db)) -> dict:
    return await orders.list_orders(db, status=status, queue=queue, q=q, page=page, size=size, admin=True)


@router.get("/orders/{order_id}")
async def admin_order(order_id: uuid.UUID, _: Principal = Depends(require_admin), db=Depends(get_db)) -> dict:
    return await orders.detail(db, order_id, admin=True)


@router.post("/orders/{order_id}/start-processing")
async def start_processing(order_id: uuid.UUID, a: Principal = Depends(require_admin), db=Depends(get_db)) -> dict:
    return await orders.start_processing(db, order_id, a.user_id)


@router.post("/orders/{order_id}/cancel")
async def admin_cancel(order_id: uuid.UUID, body: AdminCancel, a: Principal = Depends(require_admin), db=Depends(get_db)) -> dict:
    if not body.reason.strip():
        raise ApiError(422, "REASON_REQUIRED", "Admin hủy đơn phải ghi lý do")
    return await orders.cancel(db, order_id, actor_type="ADMIN", actor_id=a.user_id, note=body.reason.strip())


# ------------------------------------------------------------------ vouchers (UC27, BR-VOU-01/02/15)
class VoucherBody(BaseModel):
    code: str = Field(min_length=4, max_length=20)
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    discount_type: Literal["PERCENT", "FIXED"]
    discount_value: int = Field(gt=0)
    max_discount: int | None = Field(default=None, gt=0)
    min_order_amount: int = Field(default=0, ge=0)
    starts_at: dt.datetime
    ends_at: dt.datetime
    usage_limit_total: int | None = Field(default=None, gt=0)
    usage_limit_per_user: int = Field(default=1, ge=1)
    is_active: bool = True

    @field_validator("code")
    @classmethod
    def _code(cls, v: str) -> str:
        import re
        v = v.strip().upper()
        if not re.fullmatch(r"[A-Z0-9-]{4,20}", v):
            raise ValueError("Mã 4–20 ký tự A–Z, 0–9, '-'")
        return v

    @model_validator(mode="after")
    def _rules(self):
        if self.discount_type == "PERCENT" and not 1 <= self.discount_value <= 90:
            raise ValueError("PERCENT phải từ 1 đến 90")
        if self.discount_type == "FIXED":
            if self.max_discount is not None:
                raise ValueError("Mức giảm tối đa chỉ dùng cho PERCENT")
            if self.discount_value >= self.min_order_amount:
                raise ValueError("FIXED phải nhỏ hơn giá trị đơn tối thiểu (BR-VOU-02)")
        if self.ends_at <= self.starts_at:
            raise ValueError("Thời gian kết thúc phải sau thời gian bắt đầu")
        return self


def _vview(r) -> dict:
    d = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in dict(r).items()}
    for k in ("id", "created_by", "updated_by"):
        d[k] = str(d[k]) if d.get(k) else None
    return d


@router.get("/vouchers")
async def list_vouchers(_: Principal = Depends(require_admin), db=Depends(get_db)) -> dict:
    async with db.begin():
        rows = (await db.execute(text(f"""SELECT {VOUCHER_COLUMNS},
                (SELECT count(*) FROM voucher_redemptions r WHERE r.voucher_id = v.id AND r.status = 'USED') AS used,
                (SELECT count(*) FROM voucher_redemptions r WHERE r.voucher_id = v.id AND r.status = 'RESERVED') AS reserved,
                (SELECT count(*) FROM voucher_redemptions r WHERE r.voucher_id = v.id AND r.status = 'RELEASED') AS released
              FROM vouchers v ORDER BY created_at DESC"""))).mappings().all()
    return {"items": [_vview(r) for r in rows]}


@router.post("/vouchers", status_code=201)
async def create_voucher(body: VoucherBody, a: Principal = Depends(require_admin), db=Depends(get_db)) -> dict:
    try:
        async with db.begin():
            row = (await db.execute(text(f"""
                INSERT INTO vouchers (code, name, description, discount_type, discount_value, max_discount, min_order_amount, starts_at, ends_at,
                                      usage_limit_total, usage_limit_per_user, is_active, created_by)
                VALUES (:code, :name, :desc, :t, :v, :mx, :mn, :s, :e, :lt, :lu, :act, :by) RETURNING {VOUCHER_COLUMNS}"""),
                {"code": body.code, "name": body.name, "desc": body.description, "t": body.discount_type, "v": body.discount_value,
                 "mx": body.max_discount, "mn": body.min_order_amount, "s": body.starts_at, "e": body.ends_at, "lt": body.usage_limit_total,
                 "lu": body.usage_limit_per_user, "act": body.is_active, "by": str(a.user_id)})).mappings().one()
    except IntegrityError:
        raise ApiError(409, "CODE_EXISTS", "Mã giảm giá đã tồn tại")
    return _vview(row)


@router.put("/vouchers/{voucher_id}")
async def update_voucher(voucher_id: uuid.UUID, body: VoucherBody, a: Principal = Depends(require_admin), db=Depends(get_db)) -> dict:
    """After the first redemption: type, value, max discount and minimum cannot change; limits never below what is used;
    extend, rename, deactivate are allowed (BR-VOU-15). Vouchers are never deleted."""
    async with db.begin():
        cur = (await db.execute(text(f"SELECT {VOUCHER_COLUMNS} FROM vouchers WHERE id = :i FOR UPDATE"), {"i": str(voucher_id)})).mappings().first()
        if cur is None:
            raise ApiError(404, "VOUCHER_NOT_FOUND", "Voucher không tồn tại")
        if body.code != cur["code"]:
            raise ApiError(422, "CODE_IMMUTABLE", "Không đổi mã voucher")
        ever_used = (await db.execute(text("SELECT count(*) FROM voucher_redemptions WHERE voucher_id = :i"), {"i": str(voucher_id)})).scalar_one()
        locked = ("discount_type", "discount_value", "max_discount", "min_order_amount")
        if ever_used and any(getattr(body, f) != cur[f] for f in locked):
            raise ApiError(409, "VOUCHER_IN_USE", "Voucher đã có lượt dùng: không đổi loại, giá trị, mức giảm tối đa, đơn tối thiểu")
        if body.usage_limit_total is not None and body.usage_limit_total < cur["redeemed_count"]:
            raise ApiError(422, "LIMIT_BELOW_USED", "Tổng lượt không được thấp hơn số lượt đang giữ/đã dùng")
        row = (await db.execute(text(f"""
            UPDATE vouchers SET name = :name, description = :desc, discount_type = :t, discount_value = :v, max_discount = :mx,
                                min_order_amount = :mn, starts_at = :s, ends_at = :e, usage_limit_total = :lt, usage_limit_per_user = :lu,
                                is_active = :act, updated_by = :by, updated_at = now()
             WHERE id = :i RETURNING {VOUCHER_COLUMNS}"""),
            {"i": str(voucher_id), "name": body.name, "desc": body.description, "t": body.discount_type, "v": body.discount_value,
             "mx": body.max_discount, "mn": body.min_order_amount, "s": body.starts_at, "e": body.ends_at, "lt": body.usage_limit_total,
             "lu": body.usage_limit_per_user, "act": body.is_active, "by": str(a.user_id)})).mappings().one()
    return _vview(row)
