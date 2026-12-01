"""Internal API (Gateway blocks /internal/*). Caller: order-service.

Target contracts: S1 POST /internal/books/lookup; S2 POST /internal/reservations; A2 release / consume / delivered /
return-inspection. Receivers are idempotent through the reservation state and the ledger's UNIQUE (order, book, type);
they do NOT require contiguous aggregate_seq (P6-01 receiver contract).

The P6-03 transitional endpoints for the baseline Order service (/internal/books/batch, /internal/inventory/reserve|release,
keyed uuid5(order_code)) were removed in P6-04: Order now calls S1/S2/A2 with the order id. Reservations created by
those endpoints keep their uuid5 key; Order addresses them with bookstore_shared.contracts.legacy_reservation_id.
"""
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app import inventory
from app.books import PEOPLE
from app.database import get_db
from app.schemas import DeliveredBody, LookupBody, ReleaseBody, ReserveBody, ReturnInspectionBody
from app.security import internal_caller

router = APIRouter(prefix="/internal", tags=["Internal Catalog & Inventory"], include_in_schema=False)
order_only = internal_caller("order-service")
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
