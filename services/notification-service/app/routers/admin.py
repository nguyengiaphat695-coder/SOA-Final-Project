"""UC29 (SHOULD, BR-NTF-14): admin lists mails and re-sends a FAILED one. Token mails are never re-sent
(the link would carry an old token): 409 TOKEN_MAIL_NOT_RESENDABLE, also enforced by ck_ntf_token_resend."""
import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from app.templates import TOKEN_TYPES
from bookstore_shared.auth import Principal, decode_access_token, require_role
from bookstore_shared.errors import ApiError

router = APIRouter(prefix="/api/v1/admin/notifications", tags=["Admin"])
bearer = HTTPBearer(auto_error=False)
COLUMNS = ("id, event_key, type, source_service, status, attempt_count, last_error, sent_at, is_tombstone, resent_at, "
           "created_at, updated_at")
STATUSES = {"PENDING", "SENT", "FAILED", "SKIPPED", "CANCELLED"}


def admin(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> Principal:
    s = get_settings()
    return require_role(decode_access_token(credentials.credentials if credentials else None, s.jwt_secret_key, s.jwt_algorithm), "admin")


def _view(r) -> dict:
    keys = [c.strip() for c in COLUMNS.split(",")]
    d = dict(zip(keys, r))
    d["id"] = str(d["id"])
    d["resendable"] = d["status"] == "FAILED" and d["type"] not in TOKEN_TYPES
    return d          # never the link, address or template data


@router.get("")
async def list_notifications(status: str | None = Query(default=None), type: str | None = Query(default=None),
                             limit: int = Query(default=50, ge=1, le=200), _: Principal = Depends(admin),
                             db: AsyncSession = Depends(get_db)) -> dict:
    if status and status not in STATUSES:
        raise ApiError(422, "VALIDATION_ERROR", "Trạng thái không hợp lệ")
    rows = (await db.execute(text(f"""SELECT {COLUMNS} FROM notifications
                                       WHERE (CAST(:s AS text) IS NULL OR status = :s) AND (CAST(:t AS text) IS NULL OR type = :t)
                                       ORDER BY updated_at DESC LIMIT :lim"""), {"s": status, "t": type, "lim": limit})).all()
    return {"items": [_view(r) for r in rows]}


@router.post("/{notification_id}/resend")
async def resend_notification(notification_id: str, principal: Principal = Depends(admin), db: AsyncSession = Depends(get_db)) -> dict:
    try:
        nid = uuid.UUID(notification_id)
    except ValueError:
        raise ApiError(404, "NOT_FOUND", "Thư không tồn tại")
    async with db.begin():
        row = (await db.execute(text("SELECT type, status FROM notifications WHERE id = :id FOR UPDATE"), {"id": nid})).first()
        if row is None:
            raise ApiError(404, "NOT_FOUND", "Thư không tồn tại")
        if row[0] in TOKEN_TYPES:
            raise ApiError(409, "TOKEN_MAIL_NOT_RESENDABLE", "Thư chứa token không được gửi lại; khách tự yêu cầu thư mới")
        if row[1] != "FAILED":
            raise ApiError(409, "NOT_FAILED", "Chỉ gửi lại thư ở trạng thái FAILED")
        r = (await db.execute(text(f"""UPDATE notifications SET status = 'PENDING', attempt_count = 0, next_attempt_at = now(),
                                               last_error = NULL, resent_by = :by, resent_at = now(), updated_at = now()
                                         WHERE id = :id RETURNING {COLUMNS}"""), {"id": nid, "by": principal.user_id})).one()
    return _view(r)
