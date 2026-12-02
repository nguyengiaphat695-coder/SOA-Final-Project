"""JWT verification, role checks and resource ownership (INV-A-01, INV-A-02).

Ownership rule: a customer asking for a resource that belongs to someone else gets 404 (not 403), so the API does
not reveal that the resource exists. Each service checks ownership against `user_id` in its own database.
"""
import uuid
from dataclasses import dataclass

import jwt

from .errors import ApiError

ROLES = frozenset({"customer", "admin"})


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    role: str
    email: str = ""
    email_verified: bool = False
    display_name: str = ""

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


def decode_access_token(token: str | None, secret: str, algorithm: str = "HS256", leeway: int = 0) -> Principal:
    if not token:
        raise ApiError(401, "UNAUTHORIZED", "Thiếu mã xác thực")
    try:
        payload = jwt.decode(token, secret, algorithms=[algorithm], leeway=leeway, options={"require": ["sub", "exp"]})
        role = str(payload.get("role", ""))
        if role not in ROLES:
            raise ValueError("unknown role")
        return Principal(uuid.UUID(str(payload["sub"])), role, str(payload.get("email", "")),
                         payload.get("email_verified") is True, str(payload.get("name") or ""))
    except ApiError:
        raise
    except Exception:
        raise ApiError(401, "INVALID_TOKEN", "Token không hợp lệ hoặc đã hết hạn")


def require_role(principal: Principal, *roles: str) -> Principal:
    if principal.role not in roles:
        raise ApiError(403, "FORBIDDEN", "Không có quyền thực hiện thao tác này")
    return principal


def ensure_owner(owner_user_id, principal: Principal, *, allow_admin: bool = False, resource: str = "Tài nguyên") -> None:
    """Raise 404 unless the principal owns the resource (or is admin when allow_admin). owner_user_id None = not found."""
    if owner_user_id is not None and (str(owner_user_id) == str(principal.user_id) or (allow_admin and principal.is_admin)):
        return
    raise ApiError(404, "NOT_FOUND", f"{resource} không tồn tại")
