"""P6-01 Gateway, correlation id, access log and metrics — against a RUNNING stack.

Env: GATEWAY_BASE_URL (e.g. http://localhost:8080), GATEWAY_CONTAINER (default bookstore-api-gateway),
CATALOG_CONTAINER (default bookstore-catalog-service), PROMETHEUS_URL (optional, e.g. http://127.0.0.1:9090).
Needs the docker CLI to read container logs. Routing expectations come from docs/API_SPECIFICATION.md itself.
"""
import json
import os
import pathlib
import re
import subprocess
import time
import uuid

import httpx
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = (ROOT / "docs" / "API_SPECIFICATION.md").read_text(encoding="utf-8")
ROUTE_OF_SERVICE = {"auth-service": "auth", "catalog-service": "catalog", "order-service": "order", "payment-service": "payment",
                    "shipping-service": "shipping", "notification-service": "notification"}
BASELINE_INTERNAL = ["/internal/books/batch", "/internal/inventory/reserve", "/internal/inventory/release",
                     f"/internal/orders/{uuid.uuid4()}/payment-result", "/internal/payments", "/internal/shipments"]


def spec_endpoints():
    out, svc = [], None
    for line in SPEC.splitlines():
        m = re.match(r"^### 2\.\d+\. .*\(`([a-z-]+)`, \d+ endpoint\)", line)
        if m:
            svc = m.group(1)
            continue
        m = re.match(r"^\| `(GET|POST|PUT|PATCH|DELETE)` \| `([^`]+)` \| ([^|]+) \|", line)
        if m and svc:
            out.append((svc, m.group(1), m.group(2), m.group(3).strip()))
    return out


def concrete(path: str) -> str:
    return re.sub(r"\{[^}]+\}", lambda m: "categories" if m.group(0) == "{collection}" else str(uuid.uuid4()), path)


ENDPOINTS = spec_endpoints()
PUBLIC = [e for e in ENDPOINTS if not e[3].startswith("Nội bộ")]
INTERNAL = [e for e in ENDPOINTS if e[3].startswith("Nội bộ")]
OPTIONAL_UNIMPLEMENTED = {("order-service", "POST", "/api/v1/orders/{order_id}/reorder")}
SHIPPING_ALIASES = {("GET", "/api/v1/shipments/order/{}"), ("GET", "/api/v1/shipments/track/{}"),
                    ("GET", "/api/v1/shipments/admin/all")}
HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}


@pytest.fixture(scope="module")
def gw():
    url = os.getenv("GATEWAY_BASE_URL")
    if not url:
        pytest.skip("GATEWAY_BASE_URL chưa đặt (cần stack đang chạy)")
    return url.rstrip("/")


def logs(container: str, since: float) -> list[dict]:
    r = subprocess.run(["docker", "logs", "--since", str(int(since) - 1), container], capture_output=True, text=True, encoding="utf-8")
    out = []
    for line in (r.stdout + r.stderr).splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out, r.stdout + r.stderr


def gw_container():
    return os.getenv("GATEWAY_CONTAINER", "bookstore-api-gateway")


def wait_for_request_logs(container: str, since: float, request_id: str):
    deadline = time.monotonic() + 10
    raw = ""
    while time.monotonic() < deadline:
        parsed, raw = logs(container, since)
        matching = [record for record in parsed if record.get("request_id") == request_id]
        if matching:
            return matching, raw
        time.sleep(0.25)
    return [], raw


def test_spec_parsed():
    assert len(ENDPOINTS) == 108 and len(INTERNAL) == 23 and len(PUBLIC) == 85
    assert OPTIONAL_UNIMPLEMENTED <= {entry[:3] for entry in PUBLIC}


def test_six_swagger_and_openapi_match_implemented_inventory(gw):
    def normalize(path):
        return re.sub(r"\{[^}]+\}", "{}", path)

    project = os.getenv("TEST_STACK_PREFIX", "bookstore")
    inspect_routes = """
import json
from app.main import app
from fastapi.routing import APIRoute

print(json.dumps([(route.path, sorted(route.methods), route.include_in_schema)
                  for route in app.routes if isinstance(route, APIRoute)]))
"""
    with httpx.Client(timeout=10) as client:
        for service, prefix in ROUTE_OF_SERVICE.items():
            schema_path = f"/openapi/{prefix}.json"
            swagger = client.get(gw + f"/docs/{prefix}")
            assert swagger.status_code == 200 and schema_path in swagger.text, service
            response = client.get(gw + schema_path)
            assert response.status_code == 200, service
            paths = response.json()["paths"]
            route_set = {(method.upper(), normalize(path))
                         for path, operations in paths.items() if path.startswith(("/api/v1/", "/internal/"))
                         for method in operations if method.upper() in HTTP_METHODS}
            expected = {(method, normalize(path)) for svc, method, path, _ in ENDPOINTS
                        if svc == service and (svc, method, path) not in OPTIONAL_UNIMPLEMENTED}
            routes = subprocess.run(["docker", "exec", f"{project}-{service}", "python", "-c", inspect_routes],
                                    capture_output=True, text=True, encoding="utf-8", check=True, timeout=20)
            business_routes = {(method, normalize(path)): visible for path, methods, visible in json.loads(routes.stdout)
                               if path.startswith(("/api/v1/", "/internal/"))
                               for method in methods if method in HTTP_METHODS}
            if service == "shipping-service":
                for alias in SHIPPING_ALIASES:
                    assert business_routes.pop(alias) is False, alias
            actual = business_routes.keys()
            assert actual == expected, (service, sorted(expected - actual), sorted(actual - expected))
            visible = {route for route, published in business_routes.items() if published}
            assert route_set == visible, (service, sorted(visible - route_set), sorted(route_set - visible))


def test_every_public_endpoint_routes_to_its_service(gw):
    started = time.time()
    sent = {}
    with httpx.Client(timeout=5) as c:
        for svc, method, path, _ in PUBLIC:
            if (svc, method, path) in OPTIONAL_UNIMPLEMENTED:
                continue
            rid = "route-" + uuid.uuid4().hex[:16]
            r = c.options(gw + concrete(path), headers={"X-Request-ID": rid, "Access-Control-Request-Method": method})
            assert r.status_code == 204, (method, path, r.status_code)
            sent[rid] = (svc, method, path)
    time.sleep(1)
    by_id = {l.get("request_id"): l for l in logs(gw_container(), started)[0]}
    wrong = [(m, p, svc, by_id.get(rid, {}).get("route")) for rid, (svc, m, p) in sent.items()
             if by_id.get(rid, {}).get("route") != ROUTE_OF_SERVICE[svc]]
    assert wrong == []


def test_internal_paths_are_blocked_at_the_gateway(gw):
    paths = [concrete(p) for _, _, p, _ in INTERNAL] + BASELINE_INTERNAL
    with httpx.Client(timeout=5) as c:
        for p in paths:
            for method in ("GET", "POST"):
                r = c.request(method, gw + p, headers={"X-Internal-Token": "guess", "X-Service-Name": "order-service"})
                assert r.status_code == 403, (method, p, r.status_code)


def test_access_log_has_no_query_string_token_or_authorization(gw):
    started = time.time()
    secret, jwt_like, rid = "SECRETQS" + uuid.uuid4().hex, "FAKEJWT" + uuid.uuid4().hex, "log-" + uuid.uuid4().hex[:16]
    with httpx.Client(timeout=5) as c:
        c.get(gw + f"/api/v1/books?q=abc&token={secret}&email=someone%40example.test", headers={"Authorization": f"Bearer {jwt_like}", "X-Request-ID": rid})
        c.get(gw + f"/reset-password.html?token={secret}")
    matching, raw = wait_for_request_logs(gw_container(), started, rid)
    assert matching, "Gateway did not log the requested access"
    line = matching[0]
    assert line["uri"] == "/api/v1/books" and line["route"] == "catalog"
    catalog_matches, catalog_raw = wait_for_request_logs(os.getenv("CATALOG_CONTAINER", "bookstore-catalog-service"), started, rid)
    assert catalog_matches, "Catalog did not log the requested access"
    for text in (raw, catalog_raw):
        assert secret not in text and jwt_like not in text and "someone" not in text


def test_request_id_echoed_generated_and_unique_header(gw):
    with httpx.Client(timeout=5) as c:
        r = c.get(gw + "/api/v1/books", headers={"X-Request-ID": "client-req-0001"})
        assert r.headers.get_list("x-request-id") == ["client-req-0001"]
        for bad in ("bad id!", "x" * 80, "short"):
            r = c.get(gw + "/api/v1/books", headers={"X-Request-ID": bad})
            [rid] = r.headers.get_list("x-request-id")
            assert rid != bad and re.fullmatch(r"[0-9a-f]{32}", rid)
        r = c.get(gw + "/gateway/health")
        assert r.status_code == 200 and re.fullmatch(r"[0-9a-f]{32}", r.headers["x-request-id"])


def test_request_id_reaches_the_service_and_its_internal_call(gw):
    """Customer adds a book to the cart: gateway -> order-service -> catalog-service /internal/books/batch.
    The same X-Request-ID must appear in the gateway, order and catalog access logs."""
    started = time.time()
    email = f"rid_{uuid.uuid4().hex[:8]}@test.bookstore3p.vn"
    with httpx.Client(timeout=10) as c:
        reg = c.post(gw + "/api/v1/auth/register", json={"full_name": "Request Id", "email": email, "phone": "0912345678", "password": "Passw0rd!x"})
        assert reg.status_code in (200, 201), reg.text
        tok = c.post(gw + "/api/v1/auth/login", json={"email": email, "password": "Passw0rd!x"}).json()["access_token"]
        book = c.get(gw + "/api/v1/books").json()
        book_id = (book.get("items") or book)[0]["id"]
        rid = "chain-" + uuid.uuid4().hex[:16]
        r = c.post(gw + "/api/v1/cart/items", json={"book_id": book_id, "quantity": 1}, headers={"Authorization": f"Bearer {tok}", "X-Request-ID": rid})
        assert r.status_code < 500 and r.headers["x-request-id"] == rid
    found = {}
    for name in (gw_container(), os.getenv("ORDER_CONTAINER", "bookstore-order-service"), os.getenv("CATALOG_CONTAINER", "bookstore-catalog-service")):
        matching, _ = wait_for_request_logs(name, started, rid)
        found[name] = [record.get("message", record.get("uri")) for record in matching]
    assert all(found.values()), found
    assert any("/internal/" in m for m in found[os.getenv("CATALOG_CONTAINER", "bookstore-catalog-service")]), found


def test_error_body_carries_request_id(gw):
    with httpx.Client(timeout=5) as c:
        r = c.get(gw + "/api/v1/cart", headers={"X-Request-ID": "err-req-000001"})
    assert r.status_code == 401
    body = r.json()
    assert body["error"]["code"] and body["request_id"] == "err-req-000001" and "detail" in body


def test_all_containers_healthy():
    project = os.getenv("TEST_STACK_PREFIX")
    target = f"label=com.docker.compose.project={project}" if project else "name=bookstore-"
    r = subprocess.run(["docker", "ps", "-a", "--filter", target, "--format", "{{.Names}} {{.Status}}"],
                       check=True, capture_output=True, text=True)
    rows = [l for l in r.stdout.splitlines() if l.strip()]
    if not rows and not project:
        pytest.skip("stack not running")
    assert rows and all("(healthy)" in l for l in rows), rows


def test_prometheus_http_metrics_have_no_identifiers():
    url = os.getenv("PROMETHEUS_URL")
    if not url:
        pytest.skip("PROMETHEUS_URL chưa đặt")
    data = httpx.get(url.rstrip("/") + "/api/v1/series", params={"match[]": "http_requests_total"}, timeout=10).json()["data"]
    assert data, "no http_requests_total series scraped"
    uuid_re = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
    for s in data:
        assert set(s) <= {"__name__", "handler", "method", "status", "instance", "job"}, s
        assert not uuid_re.search(s.get("handler", "")) and "@" not in s.get("handler", ""), s


ECHO = ("import http.server, json\n"
        "class H(http.server.BaseHTTPRequestHandler):\n"
        "    def _r(self):\n"
        "        b = json.dumps({k.lower(): v for k, v in self.headers.items()}).encode()\n"
        "        self.send_response(200); self.send_header('Content-Type', 'application/json'); self.end_headers(); self.wfile.write(b)\n"
        "    do_GET = do_POST = _r\n"
        "http.server.HTTPServer(('0.0.0.0', 8002), H).serve_forever()\n")


def test_gateway_strips_client_supplied_internal_headers_at_runtime(gw):
    """Disruptive (opt-in GATEWAY_DISRUPTIVE_TESTS=1): replaces catalog-service by a header-echo container for a few
    seconds and checks what the upstream really receives."""
    if os.getenv("GATEWAY_DISRUPTIVE_TESTS") != "1":
        pytest.skip("set GATEWAY_DISRUPTIVE_TESTS=1 to run (temporarily stops catalog-service)")
    catalog = os.getenv("CATALOG_CONTAINER", "bookstore-catalog-service")
    info = json.loads(subprocess.run(["docker", "inspect", catalog], capture_output=True, text=True, check=True).stdout)[0]
    network, image = next(iter(info["NetworkSettings"]["Networks"])), info["Config"]["Image"]
    subprocess.run(["docker", "stop", catalog], check=True, capture_output=True)
    echo = "bs3p-header-echo"
    try:
        subprocess.run(["docker", "run", "-d", "--rm", "--name", echo, "--network", network, "--network-alias", "catalog-service",
                        image, "python", "-c", ECHO], check=True, capture_output=True)
        seen = None
        with httpx.Client(timeout=5) as c:
            for _ in range(40):
                r = c.get(gw + "/api/v1/books", headers={"X-Internal-Token": "client-forged-token", "X-Service-Name": "order-service",
                                                         "X-Request-ID": "strip-test-0001"})
                if r.status_code == 200 and "x-request-id" in r.text:
                    seen = r.json()
                    break
                time.sleep(0.5)
        assert seen is not None, "echo upstream not reached"
        assert "x-internal-token" not in seen and "x-service-name" not in seen, seen
        assert seen["x-request-id"] == "strip-test-0001"
    finally:
        subprocess.run(["docker", "rm", "-f", echo], capture_output=True)
        subprocess.run(["docker", "start", catalog], check=True, capture_output=True)
