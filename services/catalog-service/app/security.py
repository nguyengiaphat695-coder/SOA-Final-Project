"""JWT role check (BR-AUTH-13: every service verifies the JWT itself) and internal callers."""
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import get_settings
from bookstore_shared.auth import Principal, decode_access_token, require_role
from bookstore_shared.internal_auth import require_internal_caller

bearer_scheme = HTTPBearer(auto_error=False)


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> Principal:
    s = get_settings()
    return decode_access_token(credentials.credentials if credentials else None, s.jwt_secret_key, s.jwt_algorithm)


def require_admin(principal: Principal = Depends(current_user)) -> Principal:
    return require_role(principal, "admin")


def require_customer(principal: Principal = Depends(current_user)) -> Principal:
    return require_role(principal, "customer")


def internal_caller(*allowed: str):
    """Per-endpoint allow-list on X-Service-Name + shared token (constant time). With one shared token this is a
    declared contract, not proof of identity (bookstore_shared.internal_auth)."""
    return require_internal_caller(*allowed, token_getter=lambda: get_settings().internal_service_token)
