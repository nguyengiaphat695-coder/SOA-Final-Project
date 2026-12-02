from uuid import UUID

from fastapi import APIRouter, Depends

from app import shipments
from app.database import get_db
from app.security import get_current_user
from bookstore_shared.errors import ApiError

router = APIRouter(prefix="/api/v1", tags=["Shipping and Tracking"])


@router.get("/shipments/order/{order_id}", include_in_schema=False)
@router.get("/shipments/by-order/{order_id}")
async def get_shipment_by_order(order_id: UUID, user=Depends(get_current_user), db=Depends(get_db)):
    row = await shipments.by_order(db, order_id)
    if row is None or row["is_tombstone"] or (row["user_id"] != user.id and user.role != "admin"):
        raise ApiError(404, "SHIPMENT_NOT_FOUND", "Không tìm thấy vận đơn")
    return await shipments.private_view(db, row)


@router.get("/shipments/track/{tracking_code}", include_in_schema=False)
@router.get("/tracking/{tracking_code}")
async def track_by_code(tracking_code: str, db=Depends(get_db)):
    return await shipments.public_view(db, tracking_code)