from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text

from app import shipments
from app.database import get_db
from app.schemas import ShipmentState, ShipmentUpdate
from app.security import require_admin

router = APIRouter(prefix="/api/v1", tags=["Admin Shipments"], dependencies=[Depends(require_admin)])


@router.get("/shipments/admin/all", include_in_schema=False)
@router.get("/admin/shipments")
async def list_shipments(status: ShipmentState | None = None, page: int = Query(1, ge=1, le=100_000),
                         page_size: int = Query(20, ge=1, le=100), q: str = Query("", max_length=120), db=Depends(get_db)):
    where = """WHERE NOT is_tombstone AND (CAST(:state AS text) IS NULL OR status=:state)
               AND strpos(lower(concat_ws(' ', tracking_code, order_code, recipient_name)), lower(:q)) > 0"""
    args = {"state": status, "q": q.strip(), "size": page_size, "offset": (page - 1) * page_size}
    rows = (await db.execute(text(f"""
        SELECT * FROM shipments {where} ORDER BY updated_at DESC,id LIMIT :size OFFSET :offset
    """), args)).mappings().all()
    total = (await db.execute(text(f"SELECT count(*) FROM shipments {where}"), args)).scalar_one()
    return {"items": [dict(row) for row in rows], "total": total, "page": page, "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size}


@router.post("/admin/shipments/{shipment_id}/handover")
async def handover(shipment_id: UUID, admin=Depends(require_admin), db=Depends(get_db)):
    return await shipments.handover(db, shipment_id, admin.id)


@router.post("/admin/shipments/{shipment_id}/events")
async def update_shipment(shipment_id: UUID, body: ShipmentUpdate, admin=Depends(require_admin), db=Depends(get_db)):
    return await shipments.advance(db, shipment_id, body, admin.id)
