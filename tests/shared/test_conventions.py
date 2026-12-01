"""P6-01: shared conventions without a database — request id, error format, internal auth, JWT/ownership, HTTP client."""
import asyncio
import datetime as dt
import pathlib
import sys
import uuid

import httpx
import jwt
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "shared"))

from bookstore_shared import contracts  # noqa: E402
from bookstore_shared.auth import Principal, decode_access_token, ensure_owner, require_role  # noqa: E402
from bookstore_shared.errors import ApiError, error_body, install_error_handlers  # noqa: E402
from bookstore_shared.http_client import Contract, InternalClient  # noqa: E402
from bookstore_shared.internal_auth import check_internal_call, require_internal_caller, token_matches  # noqa: E402
from bookstore_shared.request_context import RequestIdMiddleware, accept_request_id, get_request_id, set_request_id  # noqa: E402

SECRET = "unit-test-secret-not-real"


def make_app():
    from fastapi import Depends, FastAPI
    app = FastAPI()
    app.add_middleware(RequestIdMiddleware)
    install_error_handlers(app)

    @app.get("/echo")
    async def echo():
        return {"request_id": get_request_id()}

    @app.get("/boom")
    async def boom():
        raise ApiError(409, "CHECKOUT_CHANGED", "Giá đã thay đổi", {"line": 1})

    @app.post("/internal/x", dependencies=[Depends(require_internal_caller("order-service", token_getter=lambda: SECRET))])
    async def internal():
        return {"ok": True}
    return app


def run(coro):
    return asyncio.run(coro)


async def _get(app, method, path, headers=None):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        return await c.request(method, path, headers=headers or {})


# ------------------------------------------------------------------ request id
def test_request_id_accepted_generated_and_echoed():
    app = make_app()
    r = run(_get(app, "GET", "/echo", {"X-Request-ID": "gw-1234abcd"}))
    assert r.headers["x-request-id"] == "gw-1234abcd" == r.json()["request_id"]
    r = run(_get(app, "GET", "/echo"))
    assert len(r.headers["x-request-id"]) == 32 and r.json()["request_id"] == r.headers["x-request-id"]


@pytest.mark.parametrize("bad", ["short", "x" * 65, "abc def ghi", "a\nb-injected-log", "<script>1234"])
def test_malformed_request_id_is_replaced(bad):
    assert accept_request_id(bad) != bad


def test_error_body_format_has_request_id():
    app = make_app()
    r = run(_get(app, "GET", "/boom", {"X-Request-ID": "req-00000001"}))
    assert r.status_code == 409
    assert r.json() == {"error": {"code": "CHECKOUT_CHANGED", "message": "Giá đã thay đổi", "details": {"line": 1}},
                        "request_id": "req-00000001", "detail": "Giá đã thay đổi"}


# ------------------------------------------------------------------ internal auth
def test_internal_endpoint_requires_token_and_allowed_caller():
    app = make_app()
    ok = {"X-Internal-Token": SECRET, "X-Service-Name": "order-service"}
    assert run(_get(app, "POST", "/internal/x", ok)).status_code == 200
    for headers in ({}, {"X-Internal-Token": SECRET}, {**ok, "X-Internal-Token": SECRET + "x"},
                    {**ok, "X-Service-Name": "shipping-service"}, {**ok, "X-Service-Name": "evil"}):
        r = run(_get(app, "POST", "/internal/x", headers))
        assert r.status_code == 403 and r.json()["error"]["code"] == "INTERNAL_FORBIDDEN"


def test_internal_auth_constant_time_and_config_errors():
    assert token_matches("a" * 32, "a" * 32) and not token_matches("a" * 32, "a" * 31 + "b") and not token_matches(None, "x")
    assert not token_matches("x", None)
    with pytest.raises(ApiError):
        check_internal_call(SECRET, "order-service", ["payment-service"], SECRET)
    with pytest.raises(ValueError):
        require_internal_caller("unknown-service")
    with pytest.raises(ValueError):
        require_internal_caller()


# ------------------------------------------------------------------ JWT / role / ownership
def token(**kw):
    now = dt.datetime.now(dt.timezone.utc)
    payload = {"sub": str(uuid.uuid4()), "role": "customer", "email": "a@x.vn", "exp": now + dt.timedelta(minutes=15)}
    payload.update(kw)
    return jwt.encode({k: v for k, v in payload.items() if v is not None}, kw.pop("_secret", SECRET), algorithm="HS256")


def test_jwt_valid_expired_tampered_and_roles():
    p = decode_access_token(token(), SECRET)
    assert p.role == "customer" and not p.is_admin
    cases = [token(exp=dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=1)), token(role="superuser"), token(sub=None),
             jwt.encode({"sub": str(uuid.uuid4()), "role": "admin", "exp": dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5)},
                        "other-secret", algorithm="HS256"), None, "not-a-jwt"]
    for t in cases:
        with pytest.raises(ApiError) as e:
            decode_access_token(t, SECRET)
        assert e.value.status_code == 401
    with pytest.raises(ApiError) as e:
        require_role(p, "admin")
    assert e.value.status_code == 403


def test_ownership_returns_404_for_other_users_resource():
    me, other = Principal(uuid.uuid4(), "customer"), Principal(uuid.uuid4(), "customer")
    admin = Principal(uuid.uuid4(), "admin")
    ensure_owner(me.user_id, me)
    for owner, who, allow in ((other.user_id, me, False), (None, me, False), (me.user_id, admin, False)):
        with pytest.raises(ApiError) as e:
            ensure_owner(owner, who, allow_admin=allow)
        assert e.value.status_code == 404
    ensure_owner(me.user_id, admin, allow_admin=True)


# ------------------------------------------------------------------ internal HTTP client
def counting_transport(statuses):
    calls = []

    def handler(request: httpx.Request):
        calls.append(request)
        s = statuses[min(len(calls), len(statuses)) - 1]
        if s == "timeout":
            raise httpx.ReadTimeout("slow", request=request)
        return httpx.Response(s, json={"error": {"code": "X"}} if s >= 400 else {"ok": True})
    return httpx.MockTransport(handler), calls


def test_client_propagates_headers():
    transport, calls = counting_transport([200])
    client = InternalClient("order-service", SECRET, transport=transport)
    tok = set_request_id("req-abcdef12")
    run(client.call(contracts.S3_SHIPPING_QUOTE, "POST", "http://shipping/internal/shipping-quotes", json={}))
    h = calls[0].headers
    assert (h["x-request-id"], h["x-service-name"], h["x-internal-token"]) == ("req-abcdef12", "order-service", SECRET)
    from bookstore_shared.request_context import reset_request_id
    reset_request_id(tok)


def test_retry_only_for_idempotent_contracts_and_never_on_4xx():
    idem = Contract("idem", 1.0, retries=2, backoff_s=(0, 0), idempotent=True)
    write = Contract("write", 1.0)
    t, calls = counting_transport([503, "timeout", 200])
    assert run(InternalClient("order-service", SECRET, t).call(idem, "POST", "http://x/y")).attempts == 3 and len(calls) == 3
    t, calls = counting_transport(["timeout", 200])
    with pytest.raises(ApiError) as e:
        run(InternalClient("order-service", SECRET, t).call(write, "POST", "http://x/y"))
    assert e.value.code == "UPSTREAM_TIMEOUT" and len(calls) == 1
    t, calls = counting_transport([409, 200])
    r = run(InternalClient("order-service", SECRET, t).call(idem, "POST", "http://x/y"))
    assert r.status_code == 409 and len(calls) == 1
    t, calls = counting_transport([503, 503, 503])
    with pytest.raises(ApiError) as e:
        run(InternalClient("order-service", SECRET, t).call(idem, "POST", "http://x/y"))
    assert e.value.code == "UPSTREAM_ERROR" and len(calls) == 3


def test_contracts_match_communication_matrix():
    with pytest.raises(ValueError):
        Contract("bad", 1.0, retries=1, backoff_s=(0.1,), idempotent=False)
    expect = {"S1": (2.0, 1), "S2": (3.0, 2), "S3": (2.0, 1), "S4": (5.0, 0), "S5": (10.0, 0), "S6": (2.0, 0),
              "S7": (3.0, 0), "S8": (3.0, 0), "S9": (2.0, 1)}
    assert {k: (c.timeout_s, c.retries) for k, c in contracts.ALL.items()} == expect
    assert all(c.idempotent for c in contracts.ALL.values() if c.retries)


def test_total_deadline_cuts_a_trickling_peer_and_outbox_budget_is_enforced():
    import time as _t

    async def slow(request):
        await asyncio.sleep(2)
        return httpx.Response(200, json={})
    c = InternalClient("order-service", SECRET, transport=httpx.MockTransport(slow))
    t0 = _t.monotonic()
    with pytest.raises(ApiError) as e:
        run(c.call(Contract("d", 0.3), "POST", "http://x/y"))
    assert e.value.code == "UPSTREAM_TIMEOUT" and _t.monotonic() - t0 < 0.9
    assert Contract("r", 2.0, retries=2, backoff_s=(0.5, 1.0), idempotent=True).max_duration_s == 7.5
    from bookstore_shared.outbox import HttpEventSender, OutboxWorker
    sender = HttpEventSender(c, {}, {}, contract=Contract("r", 4.0, retries=2, backoff_s=(1, 1), idempotent=True))   # up to 14 s
    with pytest.raises(ValueError):
        OutboxWorker(None, sender, lease_s=30, batch_size=5, send_timeout_s=5)
    OutboxWorker(None, HttpEventSender(c, {}, {}), lease_s=30, batch_size=5, send_timeout_s=5)
