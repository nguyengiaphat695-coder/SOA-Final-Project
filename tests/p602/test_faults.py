"""Fault scenarios on the running test stack (docker stop/start of its containers).

- Notification down while customers register, then recovers (AC-NTF-02 for account mails, BR-NTF-05/13).
- Auth outbox worker dies after the HTTP delivery and before recording it: re-delivery, Notification dedups by
  event_key, exactly one mail (AC-OBX-01: at least once + idempotent receiver).
- A token-mail event whose token expired before delivery is SKIPPED, its link removed, and it does not block the
  user's next event (BR-OBX-07, receiver contract: no contiguous seq required).
"""
import json
import os
import subprocess
import sys
import time
import uuid

import pytest

from .conftest import ROOT, cfg, docker, wait_outbox_idle, wait_until


def _restart_and_wait(name: str, url: str, path: str = "/health"):
    import httpx
    docker("start", name)
    wait_until(lambda: _ok(httpx, url + path), 90, 1, f"{name} healthy")


def _ok(httpx, url):
    try:
        return httpx.get(url, timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


def test_notification_down_then_recovers(gw, register, auth_db, mailpit):
    wait_outbox_idle(auth_db)
    docker("stop", f"{os.getenv('TEST_STACK_PREFIX', 'bookstore')}-notification-service")
    try:
        acc = register("ntfdown")                                              # business succeeds while Notification is down
        ev = wait_until(lambda: auth_db.one("""SELECT attempts, last_error FROM outbox_events WHERE aggregate_id = %(u)s
                                                AND status = 'PENDING' AND attempts >= 1 AND last_error IS NOT NULL""",
                                            {"u": acc.user_id}), 30, 0.5, "failed delivery attempt")
        assert ev[1].startswith("UPSTREAM")
        assert gw.post("/api/v1/auth/login", json={"email": acc.email, "password": acc.password}).status_code == 200
    finally:
        _restart_and_wait(f"{os.getenv('TEST_STACK_PREFIX', 'bookstore')}-notification-service", cfg("NOTIFICATION_URL"))
    mailpit.wait(acc.email, 1, 150)                                            # backoff 2, 10, 60 s ... then delivered
    wait_outbox_idle(auth_db, acc.user_id, 60)
    assert auth_db.one("SELECT status FROM outbox_events WHERE aggregate_id = %(u)s", {"u": acc.user_id})[0] == "DISPATCHED"


def test_auth_worker_dies_after_http_before_record(gw, register, auth_db, ntf_db, mailpit, internal_token):
    acc = register("crash")
    mailpit.wait(acc.email)
    wait_outbox_idle(auth_db)
    key = f"PASSWORD_RESET:{uuid.uuid4()}"
    docker("stop", f"{os.getenv('TEST_STACK_PREFIX', 'bookstore')}-auth-service")
    try:
        payload = {"event_key": key, "type": "PASSWORD_RESET", "recipient_email": acc.email, "recipient_name": "Khách",
                   "template_data": {"expires_in_minutes": 30}, "secret_link": "http://localhost:8080/reset-password.html#token=" + "C" * 43,
                   "token_expires_at": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() + 1800)), "_meta": {"request_id": "crash-test"}}
        auth_db.run("""INSERT INTO outbox_events (aggregate_type, aggregate_id, aggregate_seq, event_type, destination, payload)
                       SELECT 'USER', %(u)s, COALESCE(max(aggregate_seq), 0) + 1, 'NOTIFICATION_REQUEST', 'notification', %(p)s::jsonb
                         FROM outbox_events WHERE aggregate_type = 'USER' AND aggregate_id = %(u)s""",
                    {"u": acc.user_id, "p": json.dumps(payload)})
        env = dict(os.environ, OUTBOX_DB_URL=auth_db.url.replace("postgresql://", "postgresql+asyncpg://"),
                   NOTIFICATION_URL=cfg("NOTIFICATION_URL"), INTERNAL_SERVICE_TOKEN=internal_token, LEASE="6")
        r = subprocess.run([sys.executable, str(ROOT / "tests/p602/auth_crash_worker.py")], env=env, capture_output=True, text=True, timeout=60)
        assert r.returncode == 3 and "CRASH after_send" in r.stdout, r.stdout + r.stderr
        assert ntf_db.one("SELECT count(*) FROM notifications WHERE event_key = %(k)s", {"k": key})[0] == 1    # delivered
        ev = auth_db.one("SELECT status, attempts, claim_token IS NOT NULL FROM outbox_events WHERE payload->>'event_key' = %(k)s", {"k": key})
        assert ev == ("PENDING", 1, True)                                                                       # not recorded
    finally:
        _restart_and_wait(f"{os.getenv('TEST_STACK_PREFIX', 'bookstore')}-auth-service", cfg("AUTH_INTERNAL_URL"))
    wait_until(lambda: auth_db.one("SELECT status FROM outbox_events WHERE payload->>'event_key' = %(k)s", {"k": key})[0] == "DISPATCHED",
               90, 1, "re-delivery recorded")
    ev = auth_db.one("SELECT attempts, payload ? 'secret_link' FROM outbox_events WHERE payload->>'event_key' = %(k)s", {"k": key})
    assert ev == (2, False)                                                                                     # delivered twice
    assert ntf_db.one("SELECT count(*), max(status) FROM notifications WHERE event_key = %(k)s", {"k": key}) == (1, "SENT")
    time.sleep(2)
    resets = [m for m in mailpit.messages(acc.email) if "Đặt lại" in m["Subject"]]
    assert len(resets) == 1                                                                                     # one mail


def test_expired_token_event_is_skipped_and_does_not_block(gw, register, auth_db, ntf_db, mailpit):
    wait_outbox_idle(auth_db)
    docker("stop", f"{os.getenv('TEST_STACK_PREFIX', 'bookstore')}-notification-service")
    try:
        acc = register("skip")
        auth_db.run("""UPDATE outbox_events SET payload = jsonb_set(payload, '{token_expires_at}', to_jsonb((now() - interval '1 minute')::text))
                        WHERE aggregate_id = %(u)s""", {"u": acc.user_id})
        auth_db.run("UPDATE account_tokens SET created_at = now() - interval '2 days', expires_at = now() - interval '1 day' WHERE user_id = %(u)s",
                    {"u": acc.user_id})
        assert gw.post("/api/v1/auth/password/forgot", json={"email": acc.email}).status_code == 202   # next event, same user
    finally:
        _restart_and_wait(f"{os.getenv('TEST_STACK_PREFIX', 'bookstore')}-notification-service", cfg("NOTIFICATION_URL"))
    wait_outbox_idle(auth_db, acc.user_id, 150)
    rows = auth_db.all("SELECT aggregate_seq, status, payload ? 'secret_link' FROM outbox_events WHERE aggregate_id = %(u)s ORDER BY aggregate_seq",
                       {"u": acc.user_id})
    assert rows == [(1, "SKIPPED", False), (2, "DISPATCHED", False)]
    msgs = mailpit.wait(acc.email)
    time.sleep(2)
    subjects = [m["Subject"] for m in mailpit.messages(acc.email)]
    assert len(subjects) == 1 and "Đặt lại" in subjects[0]                                     # no expired verification mail
    assert ntf_db.one("SELECT count(*) FROM notifications WHERE recipient_email = %(e)s AND type = 'EMAIL_VERIFICATION'", {"e": acc.email})[0] == 0
