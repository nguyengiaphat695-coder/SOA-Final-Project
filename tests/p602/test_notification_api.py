"""Notification Service internal API on the running stack (AC-NTF-01, BR-NTF-04/15), health/ready/metrics."""
import datetime as dt
import uuid

import httpx
import pytest

from .conftest import cfg, wait_until


def hdr(token, caller="auth-service"):
    return {"X-Internal-Token": token, "X-Service-Name": caller}


def token_mail(email, minutes=30, key=None):
    key = key or f"PASSWORD_RESET:{uuid.uuid4()}"
    return {"event_key": key, "type": "PASSWORD_RESET", "recipient_email": email, "recipient_name": "Khách",
            "template_data": {"expires_in_minutes": 30}, "secret_link": "http://localhost:8080/reset-password.html#token=" + "t" * 43,
            "token_expires_at": (dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=minutes)).isoformat()}


def test_health_ready_metrics(ntf):
    assert ntf.get("/health").json()["status"] == "ok"
    ready = ntf.get("/ready")
    assert ready.status_code == 200 and ready.json()["checks"] == {"database": True, "schema": True, "worker": True}
    metrics = ntf.get("/metrics").text
    assert "notification_send_total" in metrics and "notification_status" in metrics


def test_prometheus_scrapes_notification():
    url = cfg("PROMETHEUS_URL")
    r = wait_until(lambda: [t for t in httpx.get(url + "/api/v1/targets", timeout=5).json()["data"]["activeTargets"]
                            if t["labels"]["job"] == "notification-service" and t["health"] == "up"], 60, 2, "notification target up")
    assert r
    q = httpx.get(url + "/api/v1/query", params={"query": 'up{job="notification-service"}'}, timeout=5).json()
    assert q["data"]["result"][0]["value"][1] == "1"


def test_create_is_idempotent_by_event_key(ntf, internal_token, ntf_db, mailpit):
    """AC-NTF-01 / BR-NTF-04: the same event twice -> one row, one mail; the late duplicate after SENT changes nothing."""
    email = f"idem_{uuid.uuid4().hex[:8]}@test.bookstore3p.vn"
    body = token_mail(email)
    r1 = ntf.post("/internal/notifications", json=body, headers=hdr(internal_token))
    r2 = ntf.post("/internal/notifications", json=body, headers=hdr(internal_token))
    assert r1.status_code == 201 and r2.status_code == 200 and r2.json()["duplicate"] is True and r1.json()["id"] == r2.json()["id"]
    mailpit.wait(email)
    wait_until(lambda: ntf_db.one("SELECT status FROM notifications WHERE event_key = %(k)s", {"k": body["event_key"]})[0] == "SENT", 30)
    late = ntf.post("/internal/notifications", json=body, headers=hdr(internal_token))
    assert late.status_code == 200 and late.json()["status"] == "SENT"
    cancel = ntf.post("/internal/notifications/cancel", json={"event_key": body["event_key"]}, headers=hdr(internal_token))
    assert cancel.status_code == 200 and cancel.json()["status"] == "SENT"                       # cancel after SENT: no-op
    import time
    time.sleep(2)
    assert len(mailpit.messages(email)) == 1
    assert ntf_db.one("SELECT count(*), max(secret_link) FROM notifications WHERE event_key = %(k)s", {"k": body["event_key"]}) == (1, None)


def test_cancel_before_create_leaves_tombstone(ntf, internal_token, ntf_db, mailpit):
    email = f"tomb_{uuid.uuid4().hex[:8]}@test.bookstore3p.vn"
    body = token_mail(email)
    c = ntf.post("/internal/notifications/cancel", json={"event_key": body["event_key"]}, headers=hdr(internal_token))
    assert c.status_code == 200 and c.json() == {"event_key": body["event_key"], "status": "CANCELLED", "tombstone": True}
    late = ntf.post("/internal/notifications", json=body, headers=hdr(internal_token))
    assert late.status_code == 200 and late.json()["status"] == "CANCELLED"
    row = ntf_db.one("SELECT status, is_tombstone, secret_link, recipient_email FROM notifications WHERE event_key = %(k)s", {"k": body["event_key"]})
    assert row == ("CANCELLED", True, None, None)
    import time
    time.sleep(3)
    assert mailpit.messages(email) == []


def test_token_already_expired_on_receipt_is_cancelled(ntf, internal_token, ntf_db):
    body = token_mail(f"exp_{uuid.uuid4().hex[:8]}@test.bookstore3p.vn", minutes=-1)
    r = ntf.post("/internal/notifications", json=body, headers=hdr(internal_token))
    assert r.status_code == 201 and r.json()["status"] == "CANCELLED"
    assert ntf_db.one("SELECT secret_link, last_error FROM notifications WHERE event_key = %(k)s", {"k": body["event_key"]}) == \
        (None, "TOKEN_EXPIRED_ON_RECEIPT")


def test_allowed_sources_and_validation(ntf, internal_token):
    body = token_mail("src@test.bookstore3p.vn")
    r = ntf.post("/internal/notifications", json=body, headers=hdr(internal_token, "order-service"))
    assert r.status_code == 422 and r.json()["error"]["code"] == "TYPE_NOT_ALLOWED"             # Order cannot send token mails
    unknown = {"event_key": "UNKNOWN:BS1", "type": "UNKNOWN", "recipient_email": "src@test.bookstore3p.vn"}
    r = ntf.post("/internal/notifications", json=unknown, headers=hdr(internal_token, "order-service"))
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    code = f"BS{uuid.uuid4().hex[:8].upper()}"
    # BR-NTF-01 includes P6-06 fulfillment emails in the integrated deployment.
    for kind in ("PAYMENT_CONFIRMED", "REFUND_REQUESTED", "REFUND_COMPLETED", "SHIPMENT_HANDED_OVER"):
        mail = {"event_key": f"{kind}:{code}", "type": kind, "recipient_email": "src@test.bookstore3p.vn",
                "template_data": {"order_code": code, "total": 218000, "payment_method": "VNPAY"}}
        assert ntf.post("/internal/notifications", json=mail, headers=hdr(internal_token, "order-service")).status_code == 201
        rejected = ntf.post("/internal/notifications", json=mail, headers=hdr(internal_token))
        assert rejected.status_code == 422 and rejected.json()["error"]["code"] == "TYPE_NOT_ALLOWED"
    order_mail = {"event_key": f"ORDER_PLACED:{code}", "type": "ORDER_PLACED", "recipient_email": "src@test.bookstore3p.vn",
                  "recipient_name": "Khách", "template_data": {"order_code": code, "total": 218000, "payment_method": "COD"}}
    r = ntf.post("/internal/notifications", json=order_mail, headers=hdr(internal_token, "order-service"))
    assert r.status_code == 201, r.text
    assert ntf.post("/internal/notifications", json=body, headers=hdr(internal_token, "catalog-service")).status_code == 403
    assert ntf.post("/internal/notifications", json=body, headers=hdr("bad" * 15)).status_code == 403
    assert ntf.post("/internal/notifications/cancel", json={"event_key": body["event_key"]},
                    headers=hdr(internal_token, "order-service")).status_code == 403
    r = ntf.post("/internal/notifications", json={**body, "event_key": "EMAIL_VERIFICATION:x"}, headers=hdr(internal_token))
    assert r.status_code == 422 and r.json()["error"]["code"] == "EVENT_KEY_INVALID"
    r = ntf.post("/internal/notifications", json={**body, "secret_link": None}, headers=hdr(internal_token))
    assert r.status_code == 422 and r.json()["error"]["code"] == "TOKEN_MAIL_INCOMPLETE"
    r = ntf.post("/internal/notifications/cancel", json={"event_key": "ORDER_PLACED:BS1"}, headers=hdr(internal_token))
    assert r.status_code == 422


def test_admin_resend_refuses_token_mail(gw, ntf_db, internal_token, ntf):
    """UC29 (SHOULD): token mails are never re-sent; non-admin refused."""
    body = token_mail(f"adm_{uuid.uuid4().hex[:8]}@test.bookstore3p.vn", minutes=-1)
    nid = ntf.post("/internal/notifications", json=body, headers=hdr(internal_token)).json()["id"]
    ntf_db.run("UPDATE notifications SET status = 'FAILED' WHERE id = %(i)s", {"i": nid})
    admin = gw.post("/api/v1/auth/login", json={"email": "admin@bookstore3p.vn", "password": cfg("SEED_ADMIN_PASSWORD")}).json()["access_token"]
    h = {"Authorization": f"Bearer {admin}"}
    listed = gw.get("/api/v1/admin/notifications", params={"status": "FAILED"}, headers=h)
    assert listed.status_code == 200
    item = next(i for i in listed.json()["items"] if i["id"] == nid)
    assert item["resendable"] is False and "secret_link" not in item and "recipient_email" not in item
    r = gw.post(f"/api/v1/admin/notifications/{nid}/resend", headers=h)
    assert r.status_code == 409 and r.json()["error"]["code"] == "TOKEN_MAIL_NOT_RESENDABLE"
    assert gw.get("/api/v1/admin/notifications").status_code == 401
