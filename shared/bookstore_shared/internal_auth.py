"""Authentication of service-to-service calls (/internal/*).

Mechanism (project scope): one shared secret X-Internal-Token, compared in constant time, plus an
allow-list of caller names per endpoint checked against X-Service-Name.

LIMIT — stated, not hidden: with a single shared token, X-Service-Name is a *claim*, not proof of identity.
Any holder of the token can claim to be any service, so the allow-list prevents mistakes and documents the
contract but does not stop impersonation by a compromised service. Real per-caller identity needs per-pair
tokens or mTLS (MICROSERVICES_ARCHITECTURE.md R-05, SHOULD). External access is prevented by the Gateway
(`/internal/*` -> 403) and by not publishing service ports.
"""
import hmac
import os
from typing import Callable, Iterable

from .errors import ApiError

TOKEN_HEADER = "X-Internal-Token"
CALLER_HEADER = "X-Service-Name"
KNOWN_SERVICES = frozenset({"auth-service", "catalog-service", "order-service", "payment-service", "shipping-service", "notification-service"})


def token_matches(presented: str | None, expected: str | None) -> bool:
    if not presented or not expected:
        return False
    return hmac.compare_digest(presented.encode("utf-8"), expected.encode("utf-8"))


def check_internal_call(token: str | None, caller: str | None, allowed: Iterable[str], expected_token: str | None) -> str:
    """Returns the caller name or raises ApiError(403). Same message for every failure (no oracle)."""
    if not token_matches(token, expected_token) or not caller or caller not in set(allowed):
        raise ApiError(403, "INTERNAL_FORBIDDEN", "Lời gọi nội bộ không được phép")
    return caller


def require_internal_caller(*allowed: str, token_getter: Callable[[], str | None] | None = None):
    """FastAPI dependency factory: Depends(require_internal_caller("order-service"))."""
    from fastapi import Header

    unknown = set(allowed) - KNOWN_SERVICES
    if unknown or not allowed:
        raise ValueError(f"invalid allowed callers: {sorted(unknown) or 'empty'}")
    get_token = token_getter or (lambda: os.environ.get("INTERNAL_SERVICE_TOKEN"))

    def dependency(x_internal_token: str | None = Header(default=None, alias=TOKEN_HEADER),
                   x_service_name: str | None = Header(default=None, alias=CALLER_HEADER)) -> str:
        return check_internal_call(x_internal_token, x_service_name, allowed, get_token())

    return dependency
