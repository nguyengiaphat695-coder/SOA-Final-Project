"""S9 — POST /internal/users/{user_id}/checkout-profile (API_SPECIFICATION 2.1). Caller: order-service only.

Read-only. Returns the CURRENT account state (active, e-mail verified) and a snapshot of an address that belongs to
user_id. The decision to refuse checkout (403 EMAIL_NOT_VERIFIED / ACCOUNT_LOCKED) is Order's (P6-04).
"""
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.schemas import CheckoutProfileBody, CheckoutProfileView
from app.security import load_user
from bookstore_shared.errors import ApiError
from bookstore_shared.internal_auth import require_internal_caller

router = APIRouter(prefix="/internal", tags=["Internal"], include_in_schema=False)
order_only = require_internal_caller("order-service", token_getter=lambda: get_settings().internal_service_token)


@router.post("/users/{user_id}/checkout-profile", response_model=CheckoutProfileView)
async def checkout_profile(user_id: str, body: CheckoutProfileBody, _: str = Depends(order_only),
                           db: AsyncSession = Depends(get_db)) -> dict:
    try:
        uid = uuid.UUID(user_id)
    except ValueError:
        raise ApiError(404, "USER_NOT_FOUND", "Tài khoản không tồn tại")
    async with db.begin():
        user = await load_user(db, uid)
        if user is None:
            raise ApiError(404, "USER_NOT_FOUND", "Tài khoản không tồn tại")
        row = (await db.execute(text("""
            SELECT id, recipient_name, recipient_phone, province, ward, street_address, legacy_district, updated_at
              FROM addresses WHERE id = :a AND user_id = :u"""), {"a": str(body.address_id), "u": str(uid)})).first()
    if row is None:      # missing, deleted or someone else's: the same answer
        raise ApiError(422, "ADDRESS_NOT_FOUND", "Địa chỉ giao hàng không tồn tại hoặc không thuộc tài khoản")
    return {
        "user_id": user.id, "is_active": user.is_active, "email_verified": user.email_verified,
        "email": user.email, "full_name": user.full_name,
        "address": {"address_id": row[0], "recipient_name": row[1], "recipient_phone": row[2], "province": row[3],
                    "ward": row[4], "street_address": row[5], "legacy_district": row[6], "address_version": row[7].isoformat()},
    }
