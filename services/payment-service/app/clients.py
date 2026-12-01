import uuid
import httpx
from fastapi import status
from app.config import get_settings
from app.exceptions import AppException
from bookstore_shared.request_context import get_request_id, new_request_id


async def notify_order_payment_result(order_id: uuid.UUID, payment_status: str) -> None:
    settings = get_settings()
    url = f"{settings.order_service_url}/internal/orders/{order_id}/payment-result"
    headers = {"X-Internal-Token": settings.internal_service_token, "X-Service-Name": "payment-service",
               "X-Request-ID": get_request_id() or new_request_id()}
    timeout = httpx.Timeout(8.0, connect=3.0)

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(url, json={"status": payment_status}, headers=headers)
    except httpx.TimeoutException:
        raise AppException(status.HTTP_504_GATEWAY_TIMEOUT, "ORDER_SERVICE_TIMEOUT", "Order Service phản hồi quá thời gian chờ")
    except httpx.RequestError:
        raise AppException(status.HTTP_503_SERVICE_UNAVAILABLE, "ORDER_SERVICE_UNAVAILABLE", "Không thể kết nối tới Order Service")

    if response.status_code >= 500:
        raise AppException(status.HTTP_502_BAD_GATEWAY, "ORDER_SERVICE_ERROR", "Order Service gặp lỗi khi đồng bộ thanh toán")
    if response.status_code >= 400:
        detail = response.json() if response.headers.get("content-type", "").startswith("application/json") else {}
        err = detail.get("error", {}) if isinstance(detail, dict) else {}
        raise AppException(
            response.status_code,
            err.get("code", "ORDER_PAYMENT_SYNC_FAILED"),
            err.get("message", "Không thể đồng bộ kết quả thanh toán"),
            err.get("details"),
        )
