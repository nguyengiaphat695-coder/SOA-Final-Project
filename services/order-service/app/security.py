"""JWT verification in this service (BR-AUTH-13) and ownership (INV-A-01). Customer resources of someone else -> 404."""
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import get_settings
from bookstore_shared.auth import Principal, decode_access_token, require_role

bearer_scheme = HTTPBearer(auto_error=False)


def current_principal(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> Principal:
    s = get_settings()
    return decode_access_token(credentials.credentials if credentials else None, s.jwt_secret_key, s.jwt_algorithm)


def require_customer(p: Principal = Depends(current_principal)) -> Principal:
    return require_role(p, "customer")


def require_admin(p: Principal = Depends(current_principal)) -> Principal:
    return require_role(p, "admin")
