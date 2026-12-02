"""P6-06 acceptance through Gateway, with PostgreSQL, Mailpit and simulated VNPay callbacks."""
from datetime import datetime, timezone
from uuid import uuid4

import httpx
import pytest

from tests.conftest import get_config
from tests.p604.conftest import _db, docker, wait_healthy, wait_until


@pytest.fixture(scope="module", autouse=True)
def isolated_stack():
    stack = get_config("TEST_STACK_PREFIX", "")
    assert stack.startswith("bs3p-p606-") or stack == "bs3p-p610-qa", "Requires isolated shipping QA"
    assert get_config("VNPAY_HASH_SECRET", "").startswith("TESTONLY")
    assert get_config("SMTP_HOST", "") == "mailpit"


def expect(reply, status=200):
    assert reply.status_code == status, reply.text
    return reply.json()


def await_record(find):
    result = wait_until(find)
    assert result is not None, "Timed out waiting for the outbox consumer"
    return result


@pytest.fixture
def flow(http_client, customer_factory, book_factory, place_order, vnpay_callback_builder):
    def create(method="COD", quantity=1):
        user, headers = customer_factory()
        book = book_factory(stock_quantity=10, sale_price=50_000)
        expect(http_client.post("/api/v1/cart/items", headers=headers,
                                json={"book_id": book["id"], "quantity": quantity}))
        placed, _ = place_order(headers, user["address_id"], method)
        order = expect(placed, 201)
        if method == "VNPAY":
            callback = vnpay_callback_builder(order["payment_url"], "00", "00")
            assert expect(http_client.get("/api/v1/payments/vnpay/ipn", params=callback))["RspCode"] == "00"
            returned = expect(http_client.get("/api/v1/payments/vnpay/return", params=callback))
            assert returned["status"] == "PAID" and returned["order_id"] == order["order_id"]
        shipment = await_record(lambda: get_shipment(http_client, order["order_id"], headers))
        assert shipment["status"] == "READY_TO_SHIP"
        return user, headers, book, order, shipment
    return create


def get_shipment(client, order_id, owner):
    response = client.get(f"/api/v1/shipments/by-order/{order_id}", headers=owner)
    if response.status_code != 404:
        return expect(response)


def shipping_event(client, admin, shipment, status, **details):
    return client.post(f"/api/v1/admin/shipments/{shipment['id']}/events", headers=admin,
                       json={"status": status, **details})


def prepare(client, admin, order_id, shipment):
    expect(client.post(f"/api/v1/admin/orders/{order_id}/start-processing", headers=admin))
    handover = f"/api/v1/admin/shipments/{shipment['id']}/handover"
    for _ in range(2):
        assert expect(client.post(handover, headers=admin))["status"] == "PICKED_UP"
    assert expect(shipping_event(client, admin, shipment, "OUT_FOR_DELIVERY"), 409)["error"]["code"] == "INVALID_TRANSITION"
    for _ in range(2):
        expect(shipping_event(client, admin, shipment, "IN_TRANSIT", location="Private fixture location"))
    expect(shipping_event(client, admin, shipment, "OUT_FOR_DELIVERY", delivery_attempt_no=1))


def internal_headers(caller="order-service"):
    return {"X-Internal-Token": get_config("INTERNAL_SERVICE_TOKEN", ""), "X-Service-Name": caller}


def mail_text(user, subject_part):
    with httpx.Client(base_url=get_config("MAILPIT_URL", ""), timeout=8) as mailbox:
        def find():
            messages = expect(mailbox.get("/api/v1/search", params={"query": f'to:"{user["email"]}"'}))["messages"]
            return [m for m in messages if subject_part in m["Subject"]] or None
        messages = await_record(find)
        assert len(messages) == 1
        return expect(mailbox.get(f"/api/v1/message/{messages[0]['ID']}"))["Text"]


def order_view(client, order_id, owner):
    return expect(client.get(f"/api/v1/orders/{order_id}", headers=owner))["order"]


def payment_view(client, order_id, owner):
    reply = client.get(f"/api/v1/payments/orders/{order_id}", headers=owner)
    return expect(reply) if reply.status_code != 404 else {}


def stock(client, book):
    return expect(client.get(f"/api/v1/books/{book['id']}"))["available"]


def test_cod_delivery_and_bulk_settlement(http_client, admin_headers, flow):
    client, admin = http_client, admin_headers
    user, owner, book, order, shipment = flow(quantity=2)
    _, other, _, pending_order, _ = flow()
    _, batch_owner, _, batch_order, batch_shipment = flow()
    oid = order["order_id"]
    pending = await_record(lambda: payment_view(client, pending_order["order_id"], other).get("cod"))
    assert pending["status"] == "COD_PENDING"
    cod = await_record(lambda: payment_view(client, oid, owner).get("cod"))
    assert cod["status"] == "COD_PENDING" and cod["amount"] == order["total"]
    assert order_view(client, oid, owner)["payment_status"] == "UNPAID"
    settle = "/api/v1/admin/cod-records/settle"
    cod_list = expect(client.get("/api/v1/admin/cod-records?status=COD_PENDING", headers=admin))
    cod_id = next(row["id"] for row in cod_list["items"] if row["order_id"] == oid)
    pending_id = next(row["id"] for row in cod_list["items"] if row["order_id"] == pending_order["order_id"])
    assert expect(client.post(settle, headers=admin, json={"cod_ids": [cod_id],
                                                          "settlement_ref": "QA-COD-early"}), 409)["error"]["code"] == "COD_NOT_COLLECTED"
    early = client.post(f"/api/v1/admin/shipments/{shipment['id']}/handover", headers=admin)
    assert expect(early, 409)["error"]["code"] == "ORDER_NOT_HANDOVERABLE"
    assert get_shipment(client, oid, owner)["status"] == "READY_TO_SHIP"
    assert expect(shipping_event(client, admin, shipment, "DELIVERED"), 409)["error"]["code"] == "INVALID_TRANSITION"
    prepare(client, admin, oid, shipment)
    assert order_view(client, oid, owner)["status"] == "SHIPPING"
    assert order_view(client, oid, owner)["payment_status"] == "UNPAID"
    assert stock(client, book) == 8
    assert client.post(f"/api/v1/admin/orders/{oid}/cancel", headers=admin, json={"reason": "Test blocked"}).status_code == 409
    for _ in range(2):
        delivered = expect(shipping_event(client, admin, shipment, "DELIVERED"))
    final = order_view(client, oid, owner)
    assert (final["status"], final["payment_status"], final["delivered_at"]) == ("DELIVERED", "PAID", delivered["delivered_at"])
    assert wait_until(lambda: payment_view(client, oid, owner).get("cod", {}).get("status") == "COLLECTED")
    assert "bàn giao" in mail_text(user, "Đã bàn giao")
    with httpx.Client(base_url=get_config("PAYMENT_INTERNAL_URL", "")) as payment:
        replay = expect(payment.post(f"/internal/cod-records/{oid}/collected", headers=internal_headers(),
                                     json={"collected_at": datetime.now(timezone.utc).isoformat()}))
        assert replay["status"] == "COLLECTED"
    batch_order_id = batch_order["order_id"]
    prepare(client, admin, batch_order_id, batch_shipment)
    expect(shipping_event(client, admin, batch_shipment, "DELIVERED"))
    assert wait_until(lambda: payment_view(client, batch_order_id, batch_owner).get("cod", {}).get("status") == "COLLECTED")
    batch_id = payment_view(client, batch_order_id, batch_owner)["cod"]["cod_id"]
    data = {"cod_ids": [pending_id, cod_id, cod_id, batch_id], "settlement_ref": "QA-COD-606"}
    expect(client.post(settle, headers=owner, json=data), 403)
    assert expect(client.post(settle, headers=admin, json=data)) == {"settled": sorted([cod_id, batch_id]), "skipped": [pending_id]}
    assert expect(client.post(settle, headers=admin, json=data)) == {"settled": [], "skipped": sorted([cod_id, batch_id, pending_id])}
    assert payment_view(client, oid, owner)["cod"]["status"] == "SETTLED"
    assert payment_view(client, pending_order["order_id"], other)["cod"]["status"] == "COD_PENDING"
    assert _db("PAYMENT_DB_NAME", "payment_db").one("""
        SELECT settlement_ref, settled_by IS NOT NULL, settled_at IS NOT NULL FROM cod_records WHERE id=%(id)s
    """, {"id": cod_id}) == ("QA-COD-606", True, True)
    logs = _db("CATALOG_DB_NAME", "catalog_db").all(
        "SELECT movement_type,quantity,available_change FROM inventory_logs WHERE order_id=%(id)s ORDER BY created_at,id",
        {"id": oid})
    assert logs == [("RESERVE", 2, -2), ("CONSUME", 2, 0)]
    assert [item["status"] for item in delivered["tracking_events"]] == [
        "READY_TO_SHIP", "PICKED_UP", "IN_TRANSIT", "OUT_FOR_DELIVERY", "DELIVERED"]
    assert _db("SHIPPING_DB_NAME", "shipping_db").one("""
        SELECT count(*), count(actor_id) FROM tracking_events WHERE shipment_id=%(id)s AND actor_type='ADMIN'
    """, {"id": shipment["id"]}) == (4, 4)


def test_vnpay_paid_delivery_with_public_privacy(http_client, admin_headers, customer_factory, flow):
    client, admin = http_client, admin_headers
    _, owner, _, order, shipment = flow("VNPAY")
    _, intruder = customer_factory(ready=False)
    oid = order["order_id"]
    assert get_shipment(client, oid, owner)["recipient_phone"]
    expect(client.get(f"/api/v1/shipments/by-order/{oid}", headers=intruder), 404)
    expect(client.get(f"/api/v1/shipments/order/{oid}", headers=intruder), 404)
    expect(client.get(f"/api/v1/shipments/by-order/{oid}"), 401)
    expect(client.get("/api/v1/admin/shipments", headers=intruder), 403)
    expect(client.post(f"/api/v1/admin/shipments/{shipment['id']}/handover", headers=intruder), 403)
    assert client.get("/internal/shipments", headers=internal_headers()).status_code == 403
    assert order_view(client, oid, owner)["payment_status"] == "PAID"
    prepare(client, admin, oid, shipment)
    assert expect(shipping_event(client, admin, shipment, "DELIVERED"))["status"] == "DELIVERED"
    assert order_view(client, oid, owner)["status"] == "DELIVERED"
    assert payment_view(client, oid, owner)["cod"] is None
    code = shipment["tracking_code"]
    views = [expect(client.get(f"/api/v1/{path}/{code}")) for path in ("tracking", "shipments/track")]
    assert views[0] == views[1]
    public = views[0]
    assert set(public) == {"tracking_code", "status", "province", "estimated_delivery_date", "events"}
    assert public["status"] == "DELIVERED" and len(public["events"]) == 5
    assert all(set(item) == {"status", "public_description", "at"} for item in public["events"])
    assert "Private fixture location" not in str(public) and shipment["order_code"] not in str(public)


@pytest.mark.parametrize("method,reason,failures", [("VNPAY", "ABSENT", 3), ("COD", "REFUSED", 1)])
def test_return_after_delivery_failure(http_client, admin_headers, flow, method, reason, failures):
    client, admin = http_client, admin_headers
    user, owner, book, order, shipment = flow(method, quantity=3)
    oid = order["order_id"]
    prepare(client, admin, oid, shipment)
    inspect = f"/api/v1/admin/orders/{oid}/return-inspection"
    lines = [{"book_id": book["id"], "restock_qty": 2, "write_off_qty": 1}]
    assert expect(client.post(inspect, headers=admin, json={"lines": lines}), 409)["error"]["code"] == "NOT_RETURNING"
    for attempt in range(1, failures + 1):
        assert expect(shipping_event(client, admin, shipment, "DELIVERY_FAILED"), 422)["error"]["code"] == "VALIDATION_ERROR"
        result = expect(shipping_event(client, admin, shipment, "DELIVERY_FAILED", delivery_attempt_no=attempt, failure_reason=reason))
        replay = expect(shipping_event(client, admin, shipment, "DELIVERY_FAILED", delivery_attempt_no=attempt, failure_reason=reason))
        assert result["failed_attempt_count"] == replay["failed_attempt_count"] == attempt
        assert stock(client, book) == 7
        if attempt < failures:
            assert result["status"] == "DELIVERY_FAILED"
            expect(shipping_event(client, admin, shipment, "OUT_FOR_DELIVERY", delivery_attempt_no=attempt + 1))
            late = expect(shipping_event(client, admin, shipment, "DELIVERY_FAILED", delivery_attempt_no=attempt, failure_reason=reason))
            assert late["status"] == "OUT_FOR_DELIVERY"
    assert result["status"] == "RETURNING" and order_view(client, oid, owner)["status"] == "RETURNING"
    assert expect(shipping_event(client, admin, shipment, "OUT_FOR_DELIVERY"), 409)["error"]["code"] == "INVALID_TRANSITION"
    assert expect(client.post(inspect, headers=admin, json={"lines": [{**lines[0], "write_off_qty": 0}]}), 422)["error"]["code"] == "QUANTITY_MISMATCH"
    expect(client.post(inspect, headers=owner, json={"lines": lines}), 403)
    assert expect(client.post(inspect, headers=admin, json={"lines": lines}))["status"] == "RETURNED"
    expect(client.post(inspect, headers=admin, json={"lines": lines}), 409)
    assert wait_until(lambda: get_shipment(client, oid, owner)["status"] == "RETURNED")
    assert stock(client, book) == 9
    stock_log = _db("CATALOG_DB_NAME", "catalog_db").all("""
        SELECT movement_type,quantity,available_change FROM inventory_logs WHERE order_id=%(id)s
        AND movement_type LIKE 'RETURN%%' ORDER BY movement_type
    """, {"id": oid})
    assert stock_log == [("RETURN_RESTOCK", 2, 2), ("RETURN_WRITE_OFF", 1, 0)]
    if method == "COD":
        assert order_view(client, oid, owner)["payment_status"] == "VOID"
        assert wait_until(lambda: payment_view(client, oid, owner).get("cod", {}).get("status") == "CANCELLED")
        assert payment_view(client, oid, owner)["refunds"] == []
    else:
        assert order_view(client, oid, owner)["payment_status"] == "REFUND_PENDING"
        finish_refund(client, admin, user, owner, order, "DELIVERY_FAILED", "RETURNED")
        assert stock(client, book) == 9


def finish_refund(client, admin, user, owner, order, reason, order_status):
    oid = order["order_id"]
    queue = "/api/v1/admin/refunds?status=REQUESTED&size=100"
    refund = await_record(lambda: next((r for r in expect(client.get(queue, headers=admin))["items"] if r["order_id"] == oid), None))
    assert (refund["reason"], refund["amount"], refund["attempt_role"]) == (reason, order["total"], "COUNTED")
    assert "đã ghi nhận yêu cầu hoàn tiền (mô phỏng)" in mail_text(user, "Yêu cầu hoàn tiền")
    complete = f"/api/v1/admin/refunds/{refund['id']}/complete"
    details = {"reference_no": "QA-REF-606", "note": "Mô phỏng trong môi trường kiểm thử"}
    expect(client.post(complete, headers=owner, json=details), 403)
    expect(client.post(complete, headers=admin, json={"reference_no": "   "}), 422)
    assert expect(client.post(complete, headers=admin, json=details))["status"] == "COMPLETED"
    assert expect(client.post(complete, headers=admin, json=details), 409)["error"]["code"] == "ALREADY_COMPLETED"
    assert wait_until(lambda: order_view(client, oid, owner)["payment_status"] == "REFUNDED")
    assert order_view(client, oid, owner)["status"] == order_status
    assert payment_view(client, oid, owner)["attempts"][0]["status"] == "REFUNDED"
    assert "Không có giao dịch chuyển tiền" in mail_text(user, "Đã ghi nhận hoàn tiền mô phỏng")
    assert _db("PAYMENT_DB_NAME", "payment_db").all("""
        SELECT status FROM outbox_events WHERE aggregate_id=%(id)s AND event_type='REFUND_COMPLETED'
    """, {"id": oid}) == [("DISPATCHED",)]


@pytest.mark.parametrize("method", ["COD", "VNPAY"])
def test_cancel_before_handover(http_client, admin_headers, flow, method):
    client, admin = http_client, admin_headers
    user, owner, book, order, shipment = flow(method)
    oid = order["order_id"]
    assert stock(client, book) == 9
    cancelled = expect(client.post(f"/api/v1/orders/{oid}/cancel", headers=owner, json={"reason_code": "OTHER"}))
    assert cancelled["status"] == "CANCELLED"
    assert wait_until(lambda: get_shipment(client, oid, owner)["status"] == "CANCELLED")
    assert stock(client, book) == 10
    expect(client.post(f"/api/v1/admin/shipments/{shipment['id']}/handover", headers=admin), 409)
    if method == "VNPAY":
        finish_refund(client, admin, user, owner, order, "ORDER_CANCELLED", "CANCELLED")
    else:
        assert wait_until(lambda: payment_view(client, oid, owner).get("cod", {}).get("status") == "CANCELLED")
        assert order_view(client, oid, owner)["payment_status"] == "VOID"


@pytest.mark.parametrize("cancelled", [False, True])
def test_excess_refunds_preserve_order_money_status(http_client, admin_headers, customer_factory, book_factory,
                                                   vnpay_order_factory, vnpay_callback_builder, cancelled):
    """AC-PAY-05 and AC-PAY-10."""
    client, admin = http_client, admin_headers
    cust = customer_factory()
    owner = cust[1]
    order = vnpay_order_factory(cust, book_factory(stock_quantity=5)["id"], 1)
    oid, first_link = order["order_id"], order["payment_url"]
    ipn = "/api/v1/payments/vnpay/ipn"
    assert expect(client.get(ipn, params=vnpay_callback_builder(first_link, "24", "02")))["RspCode"] == "00"
    second = expect(client.post(f"/api/v1/orders/{oid}/payments", headers={**owner, "Idempotency-Key": str(uuid4())}), 201)
    if cancelled:
        expect(client.post(f"/api/v1/orders/{oid}/cancel", headers=owner, json={"reason_code": "OTHER"}))
    for link in (second["payment_url"], first_link):
        assert expect(client.get(ipn, params=vnpay_callback_builder(link, "00", "00")))["RspCode"] == "00"
    expected_count = 2 if cancelled else 1

    def ready():
        refunds = payment_view(client, oid, owner).get("refunds", [])
        return refunds if len(refunds) == expected_count else None

    refunds = await_record(ready)
    expected_order = "CANCELLED" if cancelled else "CONFIRMED"
    for index, refund in enumerate(refunds):
        assert refund["attempt_role"] == "EXCESS"
        assert refund["reason"] == ("LATE_PAYMENT" if cancelled else "DUPLICATE_PAYMENT")
        url = f"/api/v1/admin/refunds/{refund['refund_id']}/complete"
        expect(client.post(url, headers=admin, json={"reference_no": f"QA-EXCESS-{index}"}))
        detail = f"/api/v1/orders/{oid}"
        assert wait_until(lambda: sum(r["status"] == "COMPLETED" for r in
                                      expect(client.get(detail, headers=owner))["refund_requests"]) == index + 1)
        result = order_view(client, oid, owner)
        expected_payment = ("REFUNDED" if index == 1 else "REFUND_PENDING") if cancelled else "PAID"
        assert (result["status"], result["payment_status"]) == (expected_order, expected_payment)


def test_cancel_before_create_and_replay_internal(http_client, admin_headers):
    oid = str(uuid4())
    body = {"order_id": oid, "order_code": "QA-P606", "user_id": str(uuid4()),
            "recipient": {"name": "QA Test", "phone": "0900000000"},
            "address": {"province": "Thành phố Hồ Chí Minh", "ward": "Phường Tân Mỹ", "street_address": "QA Only"},
            "fee": 18000, "items_count": 1}
    headers = internal_headers()
    with httpx.Client(base_url=get_config("SHIPPING_INTERNAL_URL", "")) as shipping:
        path = f"/internal/shipments/{oid}/cancel"
        expect(shipping.post(path), 403)
        expect(shipping.post(path, headers=internal_headers("payment-service")), 403)
        tombstone = expect(shipping.post(path, headers=headers))
        assert tombstone["status"] == "CANCELLED"
        for _ in range(2):
            assert expect(shipping.post("/internal/shipments", headers=headers, json=body)) == tombstone
        confirmed = {**body, "order_id": str(uuid4())}
        first = expect(shipping.post("/internal/shipments", headers=headers, json=confirmed), 201)
        assert expect(shipping.post("/internal/shipments", headers=headers, json=confirmed)) == first
        copy = get_shipment(http_client, confirmed["order_id"], admin_headers)
        assert len(copy["tracking_events"]) == 1 and copy["tracking_events"][0]["status"] == "READY_TO_SHIP"
    assert get_shipment(http_client, oid, admin_headers) is None
    assert _db("SHIPPING_DB_NAME", "shipping_db").one("""
        SELECT is_tombstone, tracking_code, (SELECT count(*) FROM tracking_events WHERE shipment_id=shipments.id)
        FROM shipments WHERE order_id=%(id)s
    """, {"id": oid}) == (True, None, 0)


def test_shipping_outage_does_not_lose_verified_payment(http_client, customer_factory, book_factory,
                                                           vnpay_order_factory, vnpay_callback_builder):
    prefix = get_config("TEST_STACK_PREFIX", "")
    container = f"{prefix}-shipping-service"
    assert docker("inspect", "-f", '{{index .Config.Labels "com.docker.compose.project"}}', container).strip() == prefix
    cust = customer_factory()
    owner = cust[1]
    order = vnpay_order_factory(cust, book_factory(stock_quantity=6)["id"], 1)
    oid = order["order_id"]
    callback = vnpay_callback_builder(order["payment_url"], "00", "00")
    docker("stop", container)
    try:
        assert expect(http_client.get("/api/v1/payments/vnpay/ipn", params=callback))["RspCode"] == "00"
        assert wait_until(lambda: order_view(http_client, oid, owner)["status"] == "CONFIRMED")
        assert payment_view(http_client, oid, owner)["attempts"][0]["status"] == "PAID"
        orders = _db("ORDER_DB_NAME", "order_db")
        def dispatch_failed():
            state = orders.one("""
                SELECT status,attempts FROM outbox_events WHERE aggregate_id=%(id)s AND event_type='CREATE_SHIPMENT'
            """, {"id": oid})
            return state and state[0] in {"PENDING", "PROCESSING"} and state[1] > 0
        assert wait_until(dispatch_failed)
        assert orders.one("""
            SELECT status FROM outbox_events WHERE aggregate_id=%(id)s AND event_type='PAYMENT_CONFIRMED'
        """, {"id": oid}) == ("PENDING",)
        assert orders.one("""
            SELECT status FROM outbox_events WHERE aggregate_id=%(id)s AND event_type='CREATE_SHIPMENT'
        """, {"id": oid}) in {("PENDING",), ("PROCESSING",)}
    finally:
        docker("start", container)
        wait_healthy(container)
    shipment = await_record(lambda: get_shipment(http_client, oid, owner))
    assert [e["status"] for e in shipment["tracking_events"]] == ["READY_TO_SHIP"]
    assert wait_until(lambda: orders.all("""
        SELECT status FROM outbox_events WHERE aggregate_id=%(id)s AND event_type IN ('CREATE_SHIPMENT','PAYMENT_CONFIRMED')
    """, {"id": oid}) == [("DISPATCHED",), ("DISPATCHED",)])
    assert _db("SHIPPING_DB_NAME", "shipping_db").one(
        "SELECT count(*) FROM shipments WHERE order_id=%(id)s", {"id": oid}) == (1,)


def test_gateway_ui_assets_and_public_rate_limit(http_client):
    for path, marker in {
        "/admin.html": "admin-refund-items", "/js/admin.js": "/return-inspection",
        "/orders.html": "track-lookup-form", "/js/orders.js": "/api/v1/shipments/by-order/",
    }.items():
        asset = http_client.get(path)
        assert asset.status_code == 200 and marker in asset.text
    codes = [http_client.get(f"/api/v1/{path}/QA-MISSING") for path in ("tracking", "shipments/track") * 12]
    assert {r.status_code for r in codes} == {404, 429}
    assert all(r.json()["error"]["code"] == "RATE_LIMITED" for r in codes if r.status_code == 429)
    assert http_client.get("/gateway/health").status_code == 200
