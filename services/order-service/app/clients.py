from typing import Any
import uuid
import httpx
from fastapi import status
from app.config import get_settings
from app.exceptions import AppException
from bookstore_shared.request_context import get_request_id, new_request_id

HTTP_TIMEOUT = httpx.Timeout(8.0, connect=3.0)


def parse_upstream_error(response: httpx.Response, default_code: str, default_message: str) -> AppException:
    try:
        payload = response.json()
    except Exception:
        payload = {}
    err = payload.get("error", {}) if isinstance(payload, dict) else {}
    return AppException(
        status_code=response.status_code,
        code=err.get("code", default_code),
        message=err.get("message", default_message),
        details=err.get("details"),
    )


async def request_service(
    method: str,
    url: str,
    service_label: str,
    json_body: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    include_internal_token: bool = True,
) -> httpx.Response:
    settings = get_settings()
    req_headers = dict(headers or {})
    req_headers["X-Request-ID"] = get_request_id() or new_request_id()
    req_headers["X-Service-Name"] = "order-service"
    if include_internal_token:
        req_headers["X-Internal-Token"] = settings.internal_service_token

    try:
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as client:
            response = await client.request(method, url, json=json_body, headers=req_headers)
    except httpx.TimeoutException:
        raise AppException(
            status.HTTP_504_GATEWAY_TIMEOUT,
            "UPSTREAM_TIMEOUT",
            f"{service_label} phản hồi quá thời gian chờ",
        )
    except httpx.RequestError:
        raise AppException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "UPSTREAM_UNAVAILABLE",
            f"Không thể kết nối tới {service_label}",
        )

    if response.status_code >= 500:
        raise AppException(
            status.HTTP_502_BAD_GATEWAY,
            "UPSTREAM_ERROR",
            f"{service_label} gặp lỗi xử lý nội bộ",
        )
    if response.status_code >= 400:
        raise parse_upstream_error(response, "UPSTREAM_REJECTED", f"Yêu cầu tới {service_label} bị từ chối")
    return response


async def fetch_books_batch(book_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, Any]]:
    if not book_ids:
        return {}
    settings = get_settings()
    url = f"{settings.catalog_service_url}/internal/books/batch"
    resp = await request_service(
        "POST",
        url,
        "Catalog Service",
        json_body={"book_ids": [str(bid) for bid in book_ids]},
    )
    items = resp.json()
    return {uuid.UUID(item["id"]): item for item in items}


async def reserve_inventory(order_code: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    settings = get_settings()
    url = f"{settings.catalog_service_url}/internal/inventory/reserve"
    resp = await request_service(
        "POST",
        url,
        "Catalog Service",
        json_body={"order_code": order_code, "items": items},
    )
    return resp.json()


async def release_inventory(order_code: str, items: list[dict[str, Any]]) -> None:
    settings = get_settings()
    url = f"{settings.catalog_service_url}/internal/inventory/release"
    await request_service(
        "POST",
        url,
        "Catalog Service",
        json_body={"order_code": order_code, "items": items},
    )


async def calculate_shipping_fee(province: str, item_count: int, subtotal: int) -> dict[str, Any]:
    settings = get_settings()
    url = f"{settings.shipping_service_url}/api/v1/shipping/calculate"
    resp = await request_service(
        "POST",
        url,
        "Shipping Service",
        json_body={"province": province, "item_count": item_count, "subtotal": subtotal},
        include_internal_token=False,
    )
    return resp.json()


async def create_shipment(payload: dict[str, Any]) -> dict[str, Any]:
    settings = get_settings()
    url = f"{settings.shipping_service_url}/internal/shipments"
    resp = await request_service("POST", url, "Shipping Service", json_body=payload)
    return resp.json()


async def cancel_shipment_by_order(order_id: uuid.UUID) -> None:
    settings = get_settings()
    url = f"{settings.shipping_service_url}/internal/shipments/order/{order_id}/cancel"
    await request_service("POST", url, "Shipping Service")


async def try_get_tracking_code(order_id: uuid.UUID, authorization: str | None) -> str | None:
    if not authorization:
        return None
    settings = get_settings()
    url = f"{settings.shipping_service_url}/api/v1/shipments/order/{order_id}"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(3.0, connect=1.5)) as client:
            resp = await client.get(url, headers={"Authorization": authorization})
            if resp.status_code == 200:
                return resp.json().get("tracking_code")
    except Exception:
        return None
    return None


async def create_payment(payload: dict[str, Any]) -> dict[str, Any]:
    settings = get_settings()
    url = f"{settings.payment_service_url}/internal/payments"
    resp = await request_service("POST", url, "Payment Service", json_body=payload)
    return resp.json()


async def mark_cod_paid(order_id: uuid.UUID) -> None:
    settings = get_settings()
    url = f"{settings.payment_service_url}/internal/payments/order/{order_id}/cod-paid"
    await request_service("POST", url, "Payment Service")


async def cancel_payment_by_order(order_id: uuid.UUID) -> None:
    settings = get_settings()
    url = f"{settings.payment_service_url}/internal/payments/order/{order_id}/cancel"
    await request_service("POST", url, "Payment Service")
