"""Internal API (Gateway blocks /internal/*). Caller: order-service.

Target contracts: S1 POST /internal/books/lookup; S2 POST /internal/reservations; A2 release / consume / delivered /
return-inspection. Receivers are idempotent through the reservation state and the ledger's UNIQUE (order, book, type);
they do NOT require contiguous aggregate_seq (P6-01 receiver contract).

TRANSITIONAL (removed in P6-04 when Order uses the target contracts): /internal/books/batch and
/internal/inventory/{reserve,release} keep the baseline Order service working. They run on the same reservation model;
the order id is derived deterministically from the baseline order_code (uuid5), so retries, tombstones and
"reserve after release" behave exactly like the target contract.
"""
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app import inventory
from app.books import PEOPLE
from app.database import get_db
from app.schemas import (DeliveredBody, LegacyBatchBody, LegacyInventoryBody, LookupBody, ReleaseBody, ReserveBody,
                         ReturnInspectionBody)
from app.security import internal_caller
from bookstore_shared.errors import ApiError

router = APIRouter(prefix="/internal", tags=["Internal Catalog & Inventory"], include_in_schema=False)
order_only = internal_caller("order-service")
LEGACY_NS = uuid.UUID("6f1b6c5e-5f2a-4c39-9a52-7d5a8b0c3e11")


def legacy_order_id(order_code: str) -> uuid.UUID:
    return uuid.uuid5(LEGACY_NS, order_code)


async def _lookup_rows(db, ids):
    return (await db.execute(text(f"""SELECT b.id, b.isbn13, b.title, b.slug, b.sale_price, b.original_price, b.is_active, b.stock_quantity,
                                             b.cover_url, {PEOPLE} AS people
                                        FROM books b WHERE b.id = ANY(CAST(:ids AS uuid[]))"""),
                             {"ids": [str(i) for i in ids]})).mappings().all()


def _names(people, role="AUTHOR"):
    import json
    people = json.loads(people) if isinstance(people, str) else (people or [])
    return [p["name"] for p in people if p["role"] == role]


# ------------------------------------------------------------------ S1
@router.post("/books/lookup")
async def lookup(body: LookupBody, _: str = Depends(order_only), db: AsyncSession = Depends(get_db)) -> dict:
    rows = await _lookup_rows(db, body.book_ids)
    return {"books": [{"id": str(r["id"]), "title": r["title"], "isbn13": r["isbn13"], "sale_price": r["sale_price"],
                       "is_active": r["is_active"], "available": r["stock_quantity"], "cover_url": r["cover_url"],
                       "authors": _names(r["people"])} for r in rows]}


# ------------------------------------------------------------------ S2 + A2
@router.post("/reservations")
async def reserve(body: ReserveBody, _: str = Depends(order_only), db: AsyncSession = Depends(get_db)) -> JSONResponse:
    async with db.begin():
        code, result = await inventory.reserve(db, body.order_id, [i.model_dump() for i in body.items])
    return JSONResponse(status_code=code, content=result)


@router.post("/reservations/{order_id}/release")
async def release(order_id: uuid.UUID, body: ReleaseBody | None = None, _: str = Depends(order_only), db: AsyncSession = Depends(get_db)) -> dict:
    async with db.begin():
        return await inventory.release(db, order_id, (body or ReleaseBody()).reason)


@router.post("/reservations/{order_id}/consume")
async def consume(order_id: uuid.UUID, _: str = Depends(order_only), db: AsyncSession = Depends(get_db)) -> dict:
    async with db.begin():
        return await inventory.consume(db, order_id)


@router.post("/reservations/{order_id}/delivered")
async def delivered(order_id: uuid.UUID, body: DeliveredBody, _: str = Depends(order_only), db: AsyncSession = Depends(get_db)) -> dict:
    async with db.begin():
        return await inventory.delivered(db, order_id, body.delivered_at)


@router.post("/reservations/{order_id}/return-inspection")
async def return_inspection(order_id: uuid.UUID, body: ReturnInspectionBody, _: str = Depends(order_only),
                            db: AsyncSession = Depends(get_db)) -> dict:
    async with db.begin():
        return await inventory.return_inspection(db, order_id, [l.model_dump() for l in body.lines])


# ------------------------------------------------------------------ transitional baseline contract (until P6-04)
@router.post("/books/batch")
async def legacy_batch(body: LegacyBatchBody, _: str = Depends(order_only), db: AsyncSession = Depends(get_db)) -> list[dict]:
    rows = await _lookup_rows(db, body.book_ids) if body.book_ids else []
    return [{"id": str(r["id"]), "isbn": r["isbn13"], "title": r["title"], "slug": r["slug"], "author": ", ".join(_names(r["people"])),
             "original_price": r["original_price"], "sale_price": r["sale_price"], "stock_quantity": r["stock_quantity"],
             "cover_url": r["cover_url"], "is_active": r["is_active"]} for r in rows]


@router.post("/inventory/reserve")
async def legacy_reserve(body: LegacyInventoryBody, _: str = Depends(order_only), db: AsyncSession = Depends(get_db)) -> dict:
    if not body.items:
        raise ApiError(422, "VALIDATION_ERROR", "Phiếu giữ kho cần ít nhất một dòng")
    async with db.begin():
        _, result = await inventory.reserve(db, legacy_order_id(body.order_code), [i.model_dump() for i in body.items])
        rows = {str(r["id"]): r for r in await _lookup_rows(db, [i["book_id"] for i in result["items"]])}
    items = [{"book_id": i["book_id"], "title": rows[i["book_id"]]["title"], "isbn": rows[i["book_id"]]["isbn13"],
              "cover_url": rows[i["book_id"]]["cover_url"], "unit_price": i["unit_price"], "quantity": i["quantity"],
              "line_total": i["unit_price"] * i["quantity"]} for i in result["items"]]
    return {"order_code": body.order_code, "subtotal": sum(i["line_total"] for i in items),
            "total_quantity": sum(i["quantity"] for i in items), "items": items}


@router.post("/inventory/release")
async def legacy_release(body: LegacyInventoryBody, _: str = Depends(order_only), db: AsyncSession = Depends(get_db)) -> dict:
    """The quantities sent by the caller are ignored: exactly the held lines are returned (BR-INV-08, REPRO-09)."""
    async with db.begin():
        try:
            result = await inventory.release(db, legacy_order_id(body.order_code), "LEGACY_ORDER_API")
        except ApiError as exc:
            if exc.code != "RESERVATION_CONSUMED":
                raise
            return {"message": "Đơn đã bàn giao, không trả giữ kho"}
    msg = "Tồn kho của đơn hàng này đã được hoàn trả trước đó" if result.get("already_released") or result.get("tombstone") else "Đã hoàn trả tồn kho thành công"
    return {"message": msg}
