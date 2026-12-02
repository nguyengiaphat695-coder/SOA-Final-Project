"""Synchronous contracts used by Order (MICROSERVICES_ARCHITECTURE 5.4): S1, S2, S3, S4, S9.

Timeouts and retries come from bookstore_shared.contracts, never from the call site. A transport failure (timeout,
connection refused, 5xx after the allowed retries) is reported as `Unavailable`; a 4xx answer is a business answer
returned to the caller. Nothing here holds a database transaction or lock (callers never call inside one).
"""
import uuid
from dataclasses import dataclass

from app.config import get_settings
from bookstore_shared.contracts import S1_BOOK_LOOKUP, S2_RESERVE_STOCK, S3_SHIPPING_QUOTE, S4_CREATE_ATTEMPT, S5_RECONCILE, S9_CHECKOUT_PROFILE
from bookstore_shared.errors import ApiError
from bookstore_shared.http_client import InternalClient

_client: InternalClient | None = None


def client() -> InternalClient:
    global _client
    if _client is None:
        s = get_settings()
        _client = InternalClient(s.service_name, s.internal_service_token)
    return _client


async def close() -> None:
    if _client is not None:
        await _client.aclose()


class Unavailable(Exception):
    def __init__(self, service: str, code: str):
        super().__init__(f"{service} unavailable ({code})")
        self.service, self.code = service, code


@dataclass
class Answer:
    status: int
    body: dict

    @property
    def code(self) -> str | None:
        return (self.body.get("error") or {}).get("code") if isinstance(self.body, dict) else None


async def _call(service: str, contract, method: str, url: str, body: dict) -> Answer:
    try:
        reply = await client().call(contract, method, url, json=body, upstream=service)
    except ApiError as exc:                      # timeout / connection / 5xx after retries
        raise Unavailable(service, exc.code)
    return Answer(reply.status_code, reply.body if isinstance(reply.body, dict) else {"raw": reply.body})


async def checkout_profile(user_id, address_id) -> Answer:                      # S9
    s = get_settings()
    return await _call("auth-service", S9_CHECKOUT_PROFILE, "POST", f"{s.auth_service_url}/internal/users/{user_id}/checkout-profile",
                       {"address_id": str(address_id)})


async def lookup_books(book_ids) -> dict:                                        # S1
    s = get_settings()
    if not book_ids:
        return {}
    ans = await _call("catalog-service", S1_BOOK_LOOKUP, "POST", f"{s.catalog_service_url}/internal/books/lookup",
                      {"book_ids": [str(b) for b in book_ids]})
    if ans.status != 200:
        raise Unavailable("catalog-service", f"HTTP_{ans.status}")
    return {b["id"]: b for b in ans.body["books"]}


async def reserve(reservation_id: uuid.UUID, lines: list[dict]) -> Answer:      # S2 (retried with the SAME id)
    s = get_settings()
    return await _call("catalog-service", S2_RESERVE_STOCK, "POST", f"{s.catalog_service_url}/internal/reservations",
                       {"order_id": str(reservation_id), "items": [{"book_id": l["book_id"], "quantity": l["quantity"]} for l in lines]})


async def shipping_quote(province: str, item_count: int, subtotal_after_discount: int) -> Answer:   # S3
    s = get_settings()
    return await _call("shipping-service", S3_SHIPPING_QUOTE, "POST", f"{s.shipping_service_url}/internal/shipping-quotes",
                       {"province": province, "item_count": item_count, "subtotal_after_discount": subtotal_after_discount})


async def create_payment_attempt(order: dict, client_ip: str, request_key: str) -> Answer:          # S4 (no retry)
    s = get_settings()
    return await _call("payment-service", S4_CREATE_ATTEMPT, "POST", f"{s.payment_service_url}/internal/payment-attempts",
                       {"order_id": str(order["id"]), "order_code": order["order_code"], "user_id": str(order["user_id"]),
                        "amount": order["total_amount"], "order_deadline_at": order["payment_deadline_at"].isoformat(),
                        "client_ip": client_ip, "request_key": request_key, "order_open": order["status"] == "PENDING_PAYMENT"})


async def reconcile_payment(order_id: uuid.UUID) -> Answer:
    s = get_settings()
    return await _call("payment-service", S5_RECONCILE, "POST", f"{s.payment_service_url}/internal/payment-attempts/reconcile",
                       {"order_id": str(order_id)})
