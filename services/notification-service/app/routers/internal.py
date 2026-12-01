"""Internal API for the Auth/Order outboxes (API_SPECIFICATION 2.x, MICROSERVICES_ARCHITECTURE 6.2 A1).

POST /internal/notifications          create, idempotent by UNIQUE event_key: 201 first time, 200 duplicate
POST /internal/notifications/cancel   Auth only: cancel a token mail that was superseded (BR-NTF-15)

Persist before send (BR-NTF-07): this endpoint only stores the mail; the SMTP worker sends it later.
Cancel before create (out-of-order is impossible from one Auth outbox, but a replayed/late create is not): the
cancel leaves a tombstone row (is_tombstone, CANCELLED) holding the event_key, so the late create becomes a
duplicate of a CANCELLED mail and is never sent.
"""
import datetime as dt
from typing import Literal

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.templates import SUPPORTED, TOKEN_TYPES
from bookstore_shared.errors import ApiError
from bookstore_shared.internal_auth import require_internal_caller

router = APIRouter(prefix="/internal/notifications", tags=["Internal"], include_in_schema=False)
_token = lambda: get_settings().internal_service_token          # noqa: E731
auth_or_order = require_internal_caller("auth-service", "order-service", token_getter=_token)
auth_only = require_internal_caller("auth-service", token_getter=_token)

SOURCE = {"auth-service": "AUTH", "order-service": "ORDER"}
TYPES_BY_SOURCE = {"AUTH": TOKEN_TYPES, "ORDER": {"ORDER_PLACED", "PAYMENT_CONFIRMED", "ORDER_CANCELLED", "REFUND_REQUESTED",
                                                  "REFUND_COMPLETED", "SHIPMENT_HANDED_OVER"}}
NtfType = Literal["EMAIL_VERIFICATION", "PASSWORD_RESET", "ORDER_PLACED", "PAYMENT_CONFIRMED", "ORDER_CANCELLED",
                  "REFUND_REQUESTED", "REFUND_COMPLETED", "SHIPMENT_HANDED_OVER"]


class CreateBody(BaseModel):
    event_key: str = Field(min_length=3, max_length=150)
    type: NtfType
    recipient_email: EmailStr
    recipient_name: str | None = Field(default=None, max_length=120)
    template_data: dict = Field(default_factory=dict)
    secret_link: str | None = Field(default=None, max_length=1000)
    token_expires_at: dt.datetime | None = None


class CancelBody(BaseModel):
    event_key: str = Field(min_length=3, max_length=150)
    token_expires_at: dt.datetime | None = None


def _view(row) -> dict:
    return {"id": str(row[0]), "event_key": row[1], "status": row[2]}


@router.post("")
async def create_notification(body: CreateBody, caller: str = Depends(auth_or_order), db: AsyncSession = Depends(get_db)):
    source = SOURCE[caller]
    if body.type not in TYPES_BY_SOURCE[source]:
        raise ApiError(422, "TYPE_NOT_ALLOWED", f"{caller} không được gửi loại thư {body.type}")
    if not body.event_key.startswith(body.type + ":"):
        raise ApiError(422, "EVENT_KEY_INVALID", "event_key phải bắt đầu bằng '<type>:'")
    if body.type not in SUPPORTED:
        raise ApiError(422, "TYPE_NOT_SUPPORTED", f"Loại thư {body.type} chưa được hỗ trợ ở giai đoạn này")
    if body.type in TOKEN_TYPES and (not body.secret_link or body.token_expires_at is None):
        raise ApiError(422, "TOKEN_MAIL_INCOMPLETE", "Thư chứa token cần secret_link và token_expires_at")
    expires = body.token_expires_at
    if expires is not None and expires.tzinfo is None:
        expires = expires.replace(tzinfo=dt.timezone.utc)
    async with db.begin():
        row = (await db.execute(text("""
            INSERT INTO notifications (event_key, type, source_service, recipient_email, recipient_name, template_data,
                                       secret_link, token_expires_at, status, next_attempt_at, last_error)
            SELECT :k, :t, :s, :e, :n, CAST(:d AS jsonb),
                   CASE WHEN x.expired THEN NULL ELSE CAST(:l AS text) END, CAST(:x AS timestamptz),
                   CASE WHEN x.expired THEN 'CANCELLED' ELSE 'PENDING' END,
                   CASE WHEN x.expired THEN NULL ELSE now() END,
                   CASE WHEN x.expired THEN 'TOKEN_EXPIRED_ON_RECEIPT' END
              FROM (SELECT CAST(:x AS timestamptz) IS NOT NULL AND CAST(:x AS timestamptz) <= now() AS expired) x
            ON CONFLICT (event_key) DO NOTHING
            RETURNING id, event_key, status"""),
            {"k": body.event_key, "t": body.type, "s": source, "e": str(body.recipient_email).lower(), "n": body.recipient_name,
             "d": _json(body.template_data), "l": body.secret_link, "x": expires})).first()
        if row is not None:
            return JSONResponse(status_code=201, content=_view(row))
        existing = (await db.execute(text("SELECT id, event_key, status FROM notifications WHERE event_key = :k"),
                                     {"k": body.event_key})).one()
    return JSONResponse(status_code=200, content={**_view(existing), "duplicate": True})


@router.post("/cancel")
async def cancel_notification(body: CancelBody, _: str = Depends(auth_only), db: AsyncSession = Depends(get_db)) -> dict:
    ntf_type = body.event_key.split(":", 1)[0]
    if ntf_type not in TOKEN_TYPES:
        raise ApiError(422, "NOT_CANCELLABLE", "Chỉ thư chứa token mới hủy được")
    async with db.begin():
        row = (await db.execute(text("SELECT id, status FROM notifications WHERE event_key = :k FOR UPDATE"),
                                {"k": body.event_key})).first()
        if row is None:
            tomb = (await db.execute(text("""
                INSERT INTO notifications (event_key, type, source_service, status, is_tombstone, last_error)
                VALUES (:k, :t, 'AUTH', 'CANCELLED', true, 'CANCELLED_BEFORE_CREATE')
                ON CONFLICT (event_key) DO NOTHING RETURNING id"""), {"k": body.event_key, "t": ntf_type})).first()
            if tomb is not None:
                return {"event_key": body.event_key, "status": "CANCELLED", "tombstone": True}
            row = (await db.execute(text("SELECT id, status FROM notifications WHERE event_key = :k FOR UPDATE"),
                                    {"k": body.event_key})).one()
        if row[1] == "PENDING":
            # An in-flight worker records with WHERE status='PENDING' AND attempt_count=n, so it cannot undo this.
            await db.execute(text("""UPDATE notifications SET status = 'CANCELLED', secret_link = NULL, next_attempt_at = NULL,
                                             last_error = 'SUPERSEDED', updated_at = now() WHERE id = :id"""), {"id": row[0]})
            return {"event_key": body.event_key, "status": "CANCELLED", "tombstone": False}
    return {"event_key": body.event_key, "status": row[1], "tombstone": False}      # SENT/FAILED/CANCELLED: no-op


def _json(value) -> str:
    import json
    return json.dumps(value, ensure_ascii=False, default=str)
