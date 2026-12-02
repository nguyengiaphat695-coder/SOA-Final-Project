"""Order outbox events (BR-OBX, BUSINESS_RULES 5.16 sequence table). Written inside the business transaction.

Aggregate ORDER/<order_id>, with one shared sequence. Explicitly disabled consumers keep their events PENDING with
an AWAITING_CONSUMER marker. D-47 allows the other destinations to make progress in aggregate order when opted in.
"""
import uuid

from sqlalchemy import text

from app.config import get_settings
from bookstore_shared.contracts import legacy_reservation_id
from bookstore_shared.outbox import append_event

AGG = "ORDER"
ROUTES = {
    ("catalog", "RELEASE_RESERVATION"): ("POST", "/internal/reservations/{reservation_id}/release"),
    ("catalog", "CONSUME_RESERVATION"): ("POST", "/internal/reservations/{reservation_id}/consume"),
    ("catalog", "MARK_DELIVERED"): ("POST", "/internal/reservations/{reservation_id}/delivered"),
    ("catalog", "RETURN_INSPECTION"): ("POST", "/internal/reservations/{reservation_id}/return-inspection"),
    ("payment", "CREATE_COD"): ("POST", "/internal/cod-records"),
    ("payment", "CANCEL_COD"): ("POST", "/internal/cod-records/{order_id}/cancel"),
    ("payment", "COLLECT_COD"): ("POST", "/internal/cod-records/{order_id}/collected"),
    ("payment", "REQUEST_REFUND"): ("POST", "/internal/refunds"),
    ("shipping", "CREATE_SHIPMENT"): ("POST", "/internal/shipments"),
    ("shipping", "CANCEL_SHIPMENT"): ("POST", "/internal/shipments/{order_id}/cancel"),
    ("shipping", "RETURNED_SHIPMENT"): ("POST", "/internal/shipments/{order_id}/returned"),
    ("notification", "ORDER_PLACED"): ("POST", "/internal/notifications"),
    ("notification", "ORDER_CANCELLED"): ("POST", "/internal/notifications"),
    ("notification", "PAYMENT_CONFIRMED"): ("POST", "/internal/notifications"),
    ("notification", "REFUND_REQUESTED"): ("POST", "/internal/notifications"),
    ("notification", "REFUND_COMPLETED"): ("POST", "/internal/notifications"),
    ("notification", "SHIPMENT_HANDED_OVER"): ("POST", "/internal/notifications"),
}
# A release refused because the goods were already handed over is a final business answer (BR-INV-10): the event
# leaves the queue as SKIPPED with the reason kept, and an operator warning is logged (never counted as a release).
TERMINAL_CODES = {"RESERVATION_CONSUMED"}
PHASE_OF = {"payment": "P6-05/P6-06", "shipping": "P6-06"}


async def emit(conn, order_id, event_type: str, destination: str, payload: dict) -> None:
    event_id, _ = await append_event(conn, aggregate_type=AGG, aggregate_id=order_id, event_type=event_type, destination=destination,
                                     payload=payload)
    if destination not in get_settings().enabled_destinations:
        await conn.execute(text("UPDATE outbox_events SET last_error = :m WHERE event_id = :e"),
                           {"m": f"AWAITING_CONSUMER: {destination} chưa triển khai ({PHASE_OF.get(destination, 'giai đoạn sau')}); "
                                 "sự kiện được giữ, không gửi", "e": event_id})


async def reservation_id(conn, order: dict) -> uuid.UUID:
    """Orders migrated from the baseline keep the reservation key of the baseline era (one reservation per order)."""
    migrated = (await conn.execute(text("""SELECT 1 FROM order_status_history WHERE order_id = :o AND from_status IS NULL
                                              AND reason LIKE 'MIGRATION%' LIMIT 1"""), {"o": str(order["id"])})).first()
    return legacy_reservation_id(order["order_code"]) if migrated else uuid.UUID(str(order["id"]))


def order_url(order_id) -> str:
    return f"{get_settings().public_base_url.rstrip('/')}/orders.html?id={order_id}"


def mail(order: dict, ntf_type: str) -> dict:
    """Recipient = e-mail snapshot of the order (verified at checkout, BR-NTF-03). event_key per BR-NTF-04."""
    return {"event_key": f"{ntf_type}:{order['order_code']}", "type": ntf_type, "recipient_email": order["customer_email"],
            "recipient_name": order["recipient_name"],
            "template_data": {"order_code": order["order_code"], "total": order["total_amount"], "status": order["status"],
                              "payment_method": order["payment_method"], "order_url": order_url(order["id"])}}


async def create_shipment(db, order, items_count):
    order_id = order["id"]
    await emit(db, order_id, "CREATE_SHIPMENT", "shipping", {
        "order_id": str(order_id), "order_code": order["order_code"], "user_id": str(order["user_id"]),
        "recipient": {"name": order["recipient_name"], "phone": order["recipient_phone"]},
        "address": {"province": order["province"], "ward": order["ward"], "street_address": order["street_address"]},
        "fee": order["shipping_fee"], "items_count": items_count,
    })
