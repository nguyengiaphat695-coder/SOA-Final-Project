"""S7/S8 use the shared timeouts and callers from the approved contracts."""
from datetime import datetime

from app.config import get_settings
from bookstore_shared.contracts import S7_HANDOVER, S8_SHIPPING_EVENT
from bookstore_shared.errors import ApiError
from bookstore_shared.http_client import InternalClient

settings = get_settings()
client = InternalClient("shipping-service", settings.internal_service_token)


async def order_request(contract, order_id, operation, data):
    url = f"{settings.order_service_url.rstrip('/')}/internal/orders/{order_id}/{operation}"
    try:
        reply = await client.call(contract, "POST", url, json=data, upstream="Order")
    except ApiError as exc:
        raise ApiError(503, "ORDER_UNAVAILABLE", "Order tạm thời không phản hồi") from exc
    if reply.status_code == 409:
        error = reply.body.get("error", {}) if isinstance(reply.body, dict) else {}
        raise ApiError(409, error.get("code", "INVALID_TRANSITION"), error.get("message", "Order từ chối cập nhật"))
    if reply.status_code != 200 or not isinstance(reply.body, dict):
        raise ApiError(503, "ORDER_UNAVAILABLE", "Order trả phản hồi không hợp lệ")
    return reply.body


async def handover(order_id, shipment_id):
    answer = await order_request(S7_HANDOVER, order_id, "handover", {"shipment_id": str(shipment_id)})
    if answer.get("accepted") is not True:
        raise ApiError(503, "ORDER_UNAVAILABLE", "Order chưa xác nhận bàn giao")


async def shipping_event(order_id, state, at):
    answer = await order_request(S8_SHIPPING_EVENT, order_id, "shipping-events", {"type": state, "occurred_at": at.isoformat()})
    try:
        recorded_at = datetime.fromisoformat(answer["occurred_at"])
        if answer.get("status") == state and recorded_at.utcoffset() is not None:
            return recorded_at
    except (KeyError, ValueError, TypeError):
        pass
    raise ApiError(503, "ORDER_UNAVAILABLE", "Order chưa xác nhận trạng thái giao hàng")