from dataclasses import dataclass
import uuid
import jwt
from fastapi import Depends, Header, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from app.config import get_settings
from app.exceptions import AppException
from bookstore_shared.internal_auth import require_internal_caller, token_matches

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class TokenUser:
    id: uuid.UUID
    email: str
    role: str


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> TokenUser:
    if credentials is None or not credentials.credentials:
        raise AppException(status.HTTP_401_UNAUTHORIZED, "UNAUTHORIZED", "Thiếu mã xác thực JWT")

    settings = get_settings()
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        return TokenUser(
            id=uuid.UUID(str(payload.get("sub"))),
            email=str(payload.get("email", "")),
            role=str(payload.get("role", "customer")),
        )
    except Exception:
        raise AppException(status.HTTP_401_UNAUTHORIZED, "INVALID_TOKEN", "Token không hợp lệ hoặc đã hết hạn")


def require_admin(current_user: TokenUser = Depends(get_current_user)) -> TokenUser:
    if current_user.role != "admin":
        raise AppException(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Chỉ quản trị viên mới có quyền thực hiện thao tác này")
    return current_user


def verify_internal_token(x_internal_token: str | None = Header(default=None, alias="X-Internal-Token")) -> None:
    """Router-level guard for /internal/*: shared token, constant-time comparison (P6-01)."""
    if not token_matches(x_internal_token, get_settings().internal_service_token):
        raise AppException(status.HTTP_403_FORBIDDEN, "FORBIDDEN", "Token nội bộ không hợp lệ")


def internal_caller(*allowed: str):
    """Per-endpoint allow-list on X-Service-Name. With one shared token this is a declared contract, not proof of the
    caller's identity (see bookstore_shared.internal_auth)."""
    return require_internal_caller(*allowed, token_getter=lambda: get_settings().internal_service_token)
