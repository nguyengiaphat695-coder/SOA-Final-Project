"""P6-09 focused acceptance on an empty, dedicated Docker QA stack."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx
import pytest

from tests.conftest import get_config
from tests.p604.conftest import _db, docker, wait_healthy, wait_until
from tests.p606.test_fulfillment import await_record, expect, get_shipment, prepare, shipping_event

JOBS = {"api-gateway", "auth-service", "catalog-service", "order-service", "shipping-service",
        "payment-service", "notification-service"}
SUMMARIES = [f"/api/v1/admin/{service}/summary" for service in ("orders", "payments", "catalog")]


@pytest.fixture(scope="module", autouse=True)
def isolated_stack():
    assert get_config("TEST_STACK_PREFIX", "") in {"bs3p-p609-qa", "bs3p-p610-qa"}
    assert get_config("VNPAY_HASH_SECRET", "").startswith("TESTONLY")
    assert get_config("SMTP_HOST", "") == "mailpit"


@pytest.fixture(scope="session")
def http_client(gateway_url):
    # Allow the isolated host to complete login during a cold start. Gateway timeouts are unchanged.
    with httpx.Client(base_url=gateway_url, timeout=35) as client:
        assert client.get("/gateway/health").status_code == 200
        yield client


@pytest.fixture(scope="module")
def prometheus():
    with httpx.Client(base_url=get_config("PROMETHEUS_URL", ""), timeout=8) as client:
        def query(expression):
            response = expect(client.get("/api/v1/query", params={"query": expression}))
            return response["data"]["result"]
        yield query


def sample(query, expression):
    rows = query(expression)
    return float(rows[0]["value"][1]) if rows else None


def test_scrapes_and_http_counter(http_client, prometheus):
    assert wait_until(lambda: {row["metric"]["job"] for row in prometheus("up == 1")} >= JOBS, timeout=65)
    assert sample(prometheus, "nginx_up") == 1
    base = sample(prometheus, "nginx_http_requests_total")
    assert base is not None
    catalog_requests = 'sum(http_requests_total{job="catalog-service",handler="/api/v1/books"})'
    catalog_base = sample(prometheus, catalog_requests) or 0
    rid = "p609-http-" + uuid4().hex[:16]
    for _ in range(4):
        response = http_client.get("/api/v1/books", params={"size": 1}, headers={"X-Request-ID": rid})
        assert response.status_code == 200 and response.headers["x-request-id"] == rid
    assert wait_until(lambda: (sample(prometheus, "nginx_http_requests_total") or 0) >= base + 4, timeout=35)
    assert wait_until(lambda: (sample(prometheus, catalog_requests) or 0) >= catalog_base + 4, timeout=35)
    for expression in ("order_stale_creating", 'payment_attempt_status{status="UNCERTAIN"}',
                       'notification_status{status="FAILED"}', "payment_refunds_requested", "payment_cod_unsettled"):
        assert sample(prometheus, expression) is not None, expression
    print("AC-OBS-01: 7 targets UP, Gateway request counter increased, Catalog route template and business gauges present")


def test_rpt_empty_authorization_and_request_id(http_client, admin_headers, customer_factory, book_factory):
    _, owner = customer_factory()
    for endpoint in SUMMARIES:
        assert http_client.get(endpoint, headers=owner).status_code == 403
        assert http_client.get(endpoint).status_code == 401
    orders, payments, catalog = [expect(http_client.get(path, headers=admin_headers)) for path in SUMMARIES]
    assert orders["orders_by_status"] == {} and orders["orders_by_day"] == {} and orders["delivered_revenue"] == 0
    assert payments["total_received"] == payments["net_received"] == payments["refunded"] == 0
    assert catalog["active"] >= 41 and catalog["stock_list_value"] > 0
    for endpoint in SUMMARIES[:2]:
        invalid = http_client.get(endpoint, headers=admin_headers, params={"date_from": "2030-01-02", "date_to": "2030-01-01"})
        assert expect(invalid, 422)["error"]["code"] == "INVALID_REPORT_PERIOD"
    book = book_factory(stock_quantity=10, sale_price=50_000)
    rid = "p609-chain-" + uuid4().hex[:16]
    canary = "p609-redacted-" + uuid4().hex
    response = http_client.post("/api/v1/cart/items", params={"verification_token": canary},
                                headers={**owner, "X-Request-ID": rid}, json={"book_id": book["id"], "quantity": 1})
    expect(response)
    assert response.headers["x-request-id"] == rid
    for service in ("api-gateway", "order-service", "catalog-service"):
        log = docker("logs", "--tail", "120", get_config("TEST_STACK_PREFIX", "") + "-" + service)
        assert rid in log, service
        assert canary not in log and owner["Authorization"].split(" ", 1)[1] not in log
    print(f"AC-OBS-01: {rid} observed in Gateway, Order and Catalog; token/Authorization canaries absent")


def test_report_receipts_refunds_and_catalog_outage(
    http_client, admin_headers, customer_factory, book_factory, place_order, vnpay_callback_builder, prometheus,
):
    def create(method, retry=False):
        user, owner = customer_factory()
        book = book_factory(stock_quantity=10, sale_price=50_000)
        expect(http_client.post("/api/v1/cart/items", headers=owner, json={"book_id": book["id"], "quantity": 1}))
        response, _ = place_order(owner, user["address_id"], method)
        order = expect(response, 201)
        if method == "VNPAY":
            pay_url = order["payment_url"]
            if retry:
                failed = vnpay_callback_builder(pay_url, "24", "02")
                assert expect(http_client.get("/api/v1/payments/vnpay/ipn", params=failed))["RspCode"] == "00"
                response = http_client.post(f"/api/v1/orders/{order['order_id']}/payments",
                                            headers={**owner, "Idempotency-Key": str(uuid4())})
                pay_url = expect(response, 201)["payment_url"]
            callback = vnpay_callback_builder(pay_url, "00", "00")
            assert expect(http_client.get("/api/v1/payments/vnpay/ipn", params=callback))["RspCode"] == "00"
            assert expect(http_client.get("/api/v1/payments/vnpay/ipn", params=callback))["RspCode"] == "02"
        shipment = await_record(lambda: get_shipment(http_client, order["order_id"], owner))
        return order, owner, shipment

    online, _, online_shipment = create("VNPAY", retry=True)
    cod, _, cod_shipment = create("COD")
    refunded, refund_owner, _ = create("VNPAY")
    prepare(http_client, admin_headers, online["order_id"], online_shipment)
    prepare(http_client, admin_headers, cod["order_id"], cod_shipment)
    catalog = get_config("TEST_STACK_PREFIX", "") + "-catalog-service"
    backlog = 'outbox_backlog{job="order-service",destination="catalog"}'
    oldest = 'outbox_oldest_pending_age_seconds{job="order-service",destination="catalog"}'
    assert wait_until(lambda: sample(prometheus, backlog) == 0, timeout=45)
    try:
        docker("stop", catalog)
        assert wait_until(lambda: sample(prometheus, 'up{job="catalog-service"}') == 0, timeout=45)
        assert http_client.get(SUMMARIES[2], headers=admin_headers).status_code in (502, 503, 504)
        for path in SUMMARIES[:2]:
            expect(http_client.get(path, headers=admin_headers))
        expect(shipping_event(http_client, admin_headers, cod_shipment, "DELIVERED"))
        assert wait_until(lambda: (sample(prometheus, backlog) or 0) >= 1, timeout=45)
        assert wait_until(lambda: (sample(prometheus, oldest) or 0) > 0, timeout=45)
        print(f"AC-OBS-01: Catalog DOWN, Order → Catalog backlog={sample(prometheus, backlog)}, oldest={sample(prometheus, oldest):.1f}s")
    finally:
        docker("start", catalog)
        wait_healthy(catalog)
    assert wait_until(lambda: sample(prometheus, 'up{job="catalog-service"}') == 1 and sample(prometheus, backlog) == 0
                      and sample(prometheus, oldest) == 0, timeout=65)
    print("AC-OBS-01: Catalog UP; backlog and oldest age returned to 0")
    expect(shipping_event(http_client, admin_headers, online_shipment, "DELIVERED"))
    oid = refunded["order_id"]
    expect(http_client.post(f"/api/v1/orders/{oid}/cancel", headers=refund_owner, json={"reason_code": "OTHER"}))
    refund = await_record(lambda: next((item for item in expect(http_client.get("/api/v1/admin/refunds?status=REQUESTED",
                         headers=admin_headers))["items"] if item["order_id"] == oid), None))
    today = datetime.now(timezone(timedelta(hours=7))).date()
    period = {"date_from": today.isoformat(), "date_to": today.isoformat()}
    pending = expect(http_client.get(SUMMARIES[1], headers=admin_headers, params=period))
    assert pending["refund_requested"] == refunded["total"] and pending["refunded"] == 0
    expect(http_client.post(f"/api/v1/admin/refunds/{refund['id']}/complete", headers=admin_headers,
                            json={"reference_no": "P609-MOCK-REFUND", "note": "Kiểm chứng dashboard QA"}))
    order_summary = expect(http_client.get(SUMMARIES[0], headers=admin_headers, params=period))
    payment = expect(http_client.get(SUMMARIES[1], headers=admin_headers, params=period))
    received = online["total"] + cod["total"] + refunded["total"]
    assert order_summary["orders_by_status"] == {"DELIVERED": 2, "CANCELLED": 1}
    assert order_summary["orders_by_day"][today.isoformat()] == order_summary["orders_by_status"]
    assert order_summary["delivered_revenue"] == online["total"] + cod["total"]
    assert order_summary["delivered_goods"] + order_summary["delivered_shipping"] == order_summary["delivered_revenue"]
    assert payment == dict(total_received=received, vnpay_received=online["total"] + refunded["total"],
                           cod_collected=cod["total"], cod_settled=0, cod_unsettled=cod["total"],
                           refund_requested=0, refunded=refunded["total"], net_received=received - refunded["total"])
    tomorrow = (today + timedelta(days=1)).isoformat()
    assert expect(http_client.get(SUMMARIES[1], headers=admin_headers, params={"date_from": tomorrow}))["total_received"] == 0
    print("AC-RPT-01:", {k: order_summary[k] for k in ("delivered_revenue", "delivered_goods", "delivered_shipping")}, payment)


def test_database_roles_own_only_their_database():
    roles = ("auth", "catalog", "order", "shipping", "payment", "notification")
    db = _db("AUTH_DB_NAME", "auth_db")
    connection = db.all("""
        SELECT r.rolname, d.datname, has_database_privilege(r.rolname, d.datname, 'CONNECT')
        FROM pg_roles r CROSS JOIN pg_database d
        WHERE r.rolname = ANY(%(roles)s) AND d.datname = ANY(%(databases)s)
    """, {"roles": [f"{name}_user" for name in roles], "databases": [f"{name}_db" for name in roles]})
    assert len(connection) == 36
    assert all(allowed == (role.removesuffix("_user") == database.removesuffix("_db"))
               for role, database, allowed in connection)
    print("AC-RPT-02: six own database CONNECT grants, 30 cross-service CONNECT refusals")
