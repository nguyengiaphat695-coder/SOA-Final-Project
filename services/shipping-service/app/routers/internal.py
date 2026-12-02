from uuid import UUID

from fastapi import APIRouter, Depends, Response

from app import shipments
from app.database import get_db
from app.schemas import InternalShipmentCreateBody
from app.security import internal_caller

router = APIRouter(prefix="/internal/shipments", tags=["Internal Shipments"],
                   dependencies=[Depends(internal_caller("order-service"))])


@router.post("", status_code=201)
async def create_shipment(body: InternalShipmentCreateBody, response: Response, db=Depends(get_db)):
    response.status_code, result = await shipments.create(db, body)
    return result


@router.post("/{order_id}/cancel")
async def cancel_shipment(order_id: UUID, db=Depends(get_db)):
    return await shipments.cancel(db, order_id)


@router.post("/{order_id}/returned")
async def return_shipment(order_id: UUID, db=Depends(get_db)):
    return await shipments.returned(db, order_id)