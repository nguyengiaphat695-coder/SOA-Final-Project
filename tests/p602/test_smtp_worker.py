"""Notification SMTP worker, in process, on a DISPOSABLE database (TARGET_DB_ADMIN_URL) and a local SMTP sink whose
answers the test controls (250 / 451 / 550). Covers BR-NTF-07/08/09/15: retry schedule and limit, permanent error,
cancel racing with the send, expiry check right before the send, fencing of an old worker, at-least-once with a fixed
Message-ID, SKIPPED without SMTP, and no link/address in the logs."""
import asyncio
import datetime as dt
import logging
import os
import pathlib
import socket
import ssl
import subprocess
import sys
import uuid
from urllib.parse import urlsplit, urlunsplit

import pytest
from pydantic import ValidationError

psycopg = pytest.importorskip("psycopg")
aiosmtpd = pytest.importorskip("aiosmtpd.controller")
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "shared"))
sys.path.insert(0, str(ROOT / "services" / "notification-service"))

from app.config import Settings          # noqa: E402  (notification-service package)
from app.templates import message_id      # noqa: E402
from app.worker import Claimed, SmtpWorker, TemporaryError, _smtp_send  # noqa: E402

LINK = "http://localhost:8080/verify-email.html#token=" + "S" * 43
FROM = "no-reply@bookstore3p.test"


class Sink:
    def __init__(self):
        self.mode = "250 OK"
        self.messages = []

    async def handle_DATA(self, server, session, envelope):
        if self.mode.startswith("250"):
            self.messages.append(envelope.content.decode("utf-8", "replace"))
        return self.mode


@pytest.fixture
def sink():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    handler = Sink()
    ctl = aiosmtpd.Controller(handler, hostname="127.0.0.1", port=port)
    ctl.start()
    handler.port = port
    yield handler
    ctl.stop()


@pytest.fixture
def ntfdb():
    admin = os.getenv("TARGET_DB_ADMIN_URL")
    if not admin:
        pytest.skip("TARGET_DB_ADMIN_URL chưa đặt")
    admin = admin.replace("postgresql+psycopg://", "postgresql://")
    name = f"ntfw_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    p = urlsplit(admin)
    url = urlunsplit((p.scheme, p.netloc, "/" + name, "", ""))
    env = dict(os.environ, MIGRATION_DATABASE_URL=url.replace("postgresql://", "postgresql+psycopg://"))
    env.pop("MIGRATION_EXPECTED_DB", None)
    r = subprocess.run([sys.executable, "-m", "alembic", "-c", str(ROOT / "services/notification-service/alembic.ini"), "upgrade", "head"],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    return url


def settings(url, sink=None, **kw) -> Settings:
    base = dict(_env_file=None, database_url=url.replace("postgresql://", "postgresql+asyncpg://"), internal_service_token="t" * 32,
                jwt_secret_key="j" * 32, smtp_host="127.0.0.1" if sink else "", smtp_port=sink.port if sink else 25,
                smtp_starttls=False, smtp_from=FROM, notify_retry_schedule_s="0.2,0.2,0.2,0.2,0.2", notify_lease_s=1.0)
    base.update(kw)
    return Settings(**base)


def insert(url, *, email="w@test.bookstore3p.vn", expires_min=30) -> tuple[str, str]:
    key = f"EMAIL_VERIFICATION:{uuid.uuid4()}"
    with psycopg.connect(url, autocommit=True) as c:
        nid = c.execute("""INSERT INTO notifications (event_key, type, source_service, recipient_email, recipient_name, template_data,
                                                      secret_link, token_expires_at, next_attempt_at)
                           VALUES (%s, 'EMAIL_VERIFICATION', 'AUTH', %s, 'Khách', '{"expires_in_minutes": 1440}', %s,
                                   now() + make_interval(mins => %s), now()) RETURNING id""", (key, email, LINK, expires_min)).fetchone()[0]
    return str(nid), key


def row(url, nid):
    with psycopg.connect(url) as c:
        return c.execute("SELECT status, attempt_count, secret_link, message_id, last_error FROM notifications WHERE id = %s", (nid,)).fetchone()


def run(coro_fn):
    async def wrapper():
        from sqlalchemy.ext.asyncio import create_async_engine
        holder = {}
        try:
            return await coro_fn(holder, create_async_engine)
        finally:
            if "engine" in holder:
                await holder["engine"].dispose()
    return asyncio.run(wrapper())


def make(holder, create, s, hooks=None):
    holder["engine"] = holder.get("engine") or create(s.database_url)
    return SmtpWorker(holder["engine"], s, hooks)


def test_default_retry_policy():
    s = Settings(_env_file=None, database_url="postgresql+asyncpg://x/y", internal_service_token="t" * 32, jwt_secret_key="j" * 32)
    assert s.retry_schedule == [60, 300, 900, 1800, 3600] and s.notify_max_attempts == 6      # BR-NTF-07: 1/5/15/30/60 min, 6 tries
    assert s.smtp_port == 587 and s.smtp_starttls is True                                     # Gmail profile by default
    with pytest.raises(Exception):
        Settings(_env_file=None, database_url="x", internal_service_token="t" * 32, jwt_secret_key="j" * 32, notify_max_attempts=7)


GMAIL_TEST_SETTINGS = dict(smtp_host="SMTP.GMAIL.COM.", smtp_port=587, smtp_starttls=True, smtp_username=FROM,
                           smtp_password="test-only", smtp_allowed_recipients="Team@example.test")


@pytest.mark.parametrize("override, error", [
    ({"smtp_allowed_recipients": ""}, "exact team mailboxes"),
    ({"smtp_allowed_recipients": "@example.test"}, "exact team mailboxes"),
    ({"smtp_allowed_recipients": "team@example.test, khachhang@bookstore3p.vn"}, "no seed addresses"),
    ({"smtp_starttls": False}, "STARTTLS"),
    ({"smtp_port": 25}, "port 587"),
    ({"smtp_password": ""}, "complete SMTP sender settings"),
])
def test_gmail_requires_exact_team_allowlist_and_starttls(override, error):
    with pytest.raises(ValidationError, match=error):
        settings("postgresql://x/y", **(GMAIL_TEST_SETTINGS | override))


@pytest.mark.parametrize("override, error", [
    ({"smtp_host": "mailpit"}, "requires Gmail SMTP"),
    ({"smtp_starttls": False}, "STARTTLS"),
    ({"smtp_allowed_recipients": "@example.test"}, "exact team mailboxes"),
])
def test_public_gmail_keeps_profile_validation(override, error):
    with pytest.raises(ValidationError, match=error):
        settings("postgresql://x/y", **(GMAIL_TEST_SETTINGS | {"smtp_allow_public_recipients": True} | override))


@pytest.mark.parametrize("allowlist", ["", "team@example.test"])
def test_public_gmail_delivers_new_recipient_and_blocks_seed(allowlist, monkeypatch):
    from unittest.mock import AsyncMock, Mock

    worker = SmtpWorker(None, settings("postgresql://x/y", **(GMAIL_TEST_SETTINGS | {
        "smtp_allow_public_recipients": True, "smtp_allowed_recipients": allowlist,
    })))
    finalize = AsyncMock(return_value=True)
    sender = Mock()
    monkeypatch.setattr(worker, "_exec", finalize)
    monkeypatch.setattr("app.worker._smtp_send", sender)

    def deliver(recipient):
        item = Claimed(uuid.uuid4(), f"EMAIL_VERIFICATION:{uuid.uuid4()}", "EMAIL_VERIFICATION",
                       recipient, None, {}, LINK, 1)
        return asyncio.run(worker.process(item))

    assert deliver("new+customer@example.test") == "sent"
    assert sender.call_args.args[1]["To"] == "new+customer@example.test"
    assert deliver("khachhang@bookstore3p.vn") == "skipped"
    assert deliver("admin@bookstore3p.vn") == "skipped"
    sender.assert_called_once()
    assert finalize.call_args.args[1]["err"] == "RECIPIENT_NOT_ALLOWED"


def test_gmail_rejects_unverified_certificate_before_authentication(monkeypatch):
    s = settings("postgresql://x/y", **GMAIL_TEST_SETTINGS)
    assert s.recipient_allowed("TEAM@example.test")
    assert not s.recipient_allowed("other@example.test") and not s.recipient_allowed("admin@bookstore3p.vn")

    from unittest.mock import MagicMock

    smtp = MagicMock()
    smtp.__enter__.return_value = smtp
    monkeypatch.setattr("smtplib.SMTP", lambda *args, **kwargs: smtp)

    def reject_certificate(*, context):
        assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
        raise ssl.SSLCertVerificationError("invalid test certificate")

    smtp.starttls.side_effect = reject_certificate
    with pytest.raises(TemporaryError, match="SSLCertVerificationError"):
        _smtp_send(s, MagicMock())
    smtp.login.assert_not_called()
    smtp.send_message.assert_not_called()


def test_sent_with_fixed_message_id_and_link_purged(ntfdb, sink, caplog):
    nid, key = insert(ntfdb)
    caplog.set_level(logging.DEBUG)
    out = run(lambda h, c: make(h, c, settings(ntfdb, sink)).run_once())
    assert out == "sent" and len(sink.messages) == 1
    st = row(ntfdb, nid)
    assert st[0] == "SENT" and st[1] == 1 and st[2] is None and st[3] == message_id(key, FROM)
    assert f"Message-ID: {message_id(key, FROM)}" in sink.messages[0]
    ours = " | ".join(r.getMessage() for r in caplog.records if r.name.startswith("bookstore"))   # not the test sink's own log
    assert "outcome=sent" in ours
    assert LINK not in ours and "w@test.bookstore3p.vn" not in ours and "S" * 43 not in ours


def test_cancel_during_send_is_not_overwritten(ntfdb, sink):
    """BR-NTF-15 race: the cancel lands while the SMTP call is in flight. The mail may leave (documented limit) but the
    worker's record is fenced by status='PENDING' and cannot turn CANCELLED back into SENT."""
    nid, _ = insert(ntfdb)

    def cancel(_item):
        with psycopg.connect(ntfdb, autocommit=True) as c:
            c.execute("UPDATE notifications SET status = 'CANCELLED', secret_link = NULL, next_attempt_at = NULL, last_error = 'SUPERSEDED' "
                      "WHERE id = %s", (nid,))
    out = run(lambda h, c: make(h, c, settings(ntfdb, sink), {"before_send": cancel}).run_once())
    assert out == "sent_unrecorded"
    assert row(ntfdb, nid)[:3] == ("CANCELLED", 1, None)


def test_cancelled_before_claim_is_never_sent(ntfdb, sink):
    nid, _ = insert(ntfdb)
    with psycopg.connect(ntfdb, autocommit=True) as c:
        c.execute("UPDATE notifications SET status = 'CANCELLED', secret_link = NULL, next_attempt_at = NULL WHERE id = %s", (nid,))
    assert run(lambda h, c: make(h, c, settings(ntfdb, sink)).run_once()) is None
    assert sink.messages == []


def test_expired_token_is_checked_before_send(ntfdb, sink):
    nid, _ = insert(ntfdb, expires_min=-1)
    assert run(lambda h, c: make(h, c, settings(ntfdb, sink)).run_once()) is None
    assert row(ntfdb, nid)[0] == "CANCELLED" and row(ntfdb, nid)[2] is None and row(ntfdb, nid)[4] == "TOKEN_EXPIRED"
    assert sink.messages == []


def test_temporary_errors_follow_schedule_then_failed(ntfdb, sink):
    nid, _ = insert(ntfdb)
    sink.mode = "451 4.3.0 try later"

    async def go(h, c):
        w = make(h, c, settings(ntfdb, sink))
        outcomes = []
        for _ in range(40):
            o = await w.run_once()
            if o:
                outcomes.append(o)
                if o == "failed":
                    break
            else:
                await asyncio.sleep(0.1)
        return outcomes
    outcomes = run(go)
    assert outcomes == ["retry"] * 5 + ["failed"]
    st = row(ntfdb, nid)
    assert st[0] == "FAILED" and st[1] == 6 and st[2] is None and st[4].startswith("MAX_ATTEMPTS: SMTP 451")
    assert sink.messages == []


def test_retry_delay_uses_schedule(ntfdb, sink):
    nid, _ = insert(ntfdb)
    sink.mode = "451 4.3.0 try later"
    run(lambda h, c: make(h, c, settings(ntfdb, sink, notify_retry_schedule_s="60,300,900,1800,3600")).run_once())
    with psycopg.connect(ntfdb) as c:
        delay = c.execute("SELECT EXTRACT(EPOCH FROM next_attempt_at - now()) FROM notifications WHERE id = %s", (nid,)).fetchone()[0]
    assert 50 < float(delay) <= 60                                                             # first retry after 1 minute


def test_permanent_error_fails_at_once(ntfdb, sink):
    nid, _ = insert(ntfdb)
    sink.mode = "550 5.1.1 no such user"
    assert run(lambda h, c: make(h, c, settings(ntfdb, sink)).run_once()) == "failed"
    st = row(ntfdb, nid)
    assert st[0] == "FAILED" and st[1] == 1 and st[2] is None and "550" in st[4]


def test_crash_after_send_resends_with_same_message_id(ntfdb, sink):
    """BR-NTF-09: at least once, never exactly once. The worker dies after the SMTP server accepted the mail and before
    recording SENT; after the lease another cycle re-sends it with the SAME Message-ID."""
    nid, key = insert(ntfdb)

    def die(_item):
        raise RuntimeError("worker killed after send")

    async def go(h, c):
        s = settings(ntfdb, sink)
        with pytest.raises(RuntimeError):
            await make(h, c, s, {"after_send": die}).run_once()
        assert row(ntfdb, nid)[:2] == ("PENDING", 1)
        assert await make(h, c, s).run_once() is None                                         # lease (1 s) not over yet
        await asyncio.sleep(1.2)
        return await make(h, c, s).run_once()
    assert run(go) == "sent"
    assert len(sink.messages) == 2
    ids = {line for m in sink.messages for line in m.splitlines() if line.startswith("Message-ID:")}
    assert ids == {f"Message-ID: {message_id(key, FROM)}"}
    assert row(ntfdb, nid)[:2] == ("SENT", 2)


def test_old_worker_cannot_overwrite_newer_attempt(ntfdb, sink):
    nid, _ = insert(ntfdb)

    async def go(h, c):
        s = settings(ntfdb, sink)
        old = make(h, c, s)
        item = await old.claim()                                                              # attempt 1, then "stalls"
        await asyncio.sleep(1.2)                                                              # lease over
        sink.mode = "550 5.1.1 no such user"
        assert await make(h, c, s).run_once() == "failed"                                     # attempt 2 decides FAILED
        sink.mode = "250 OK"
        return await old.process(item)                                                        # the stalled worker wakes up
    assert run(go) == "sent_unrecorded"
    assert row(ntfdb, nid)[:2] == ("FAILED", 2)


def test_no_smtp_config_means_skipped(ntfdb):
    nid, _ = insert(ntfdb)
    assert run(lambda h, c: make(h, c, settings(ntfdb, None)).run_once()) == "skipped"
    assert row(ntfdb, nid)[0] == "SKIPPED" and row(ntfdb, nid)[2] is None


def test_credentials_never_sent_without_starttls(ntfdb, sink):
    nid, _ = insert(ntfdb)
    out = run(lambda h, c: make(h, c, settings(ntfdb, sink, smtp_username="u@x", smtp_password="p")).run_once())
    assert out == "failed" and sink.messages == [] and row(ntfdb, nid)[4].startswith("CONFIG")


# ------------------------------------------------------------------ P6-04: demo recipient guard (SMTP_ALLOWED_RECIPIENTS)
def test_allowlist_parsing():
    s = settings("postgresql://x/y", None, smtp_allowed_recipients=" team1@example.com, @team.example ")
    assert s.recipient_allowed("TEAM1@example.com") and s.recipient_allowed("a@team.example")
    assert not s.recipient_allowed("khachhang@bookstore3p.vn") and not s.recipient_allowed("x@evilteam.example.org")
    assert settings("postgresql://x/y", None).recipient_allowed("anyone@anywhere.vn")      # empty = no restriction (test stack)


def test_recipient_outside_allowlist_is_skipped_not_sent(ntfdb, sink, caplog):
    blocked, _ = insert(ntfdb, email="khachhang@bookstore3p.vn")
    caplog.set_level(logging.DEBUG)
    s = settings(ntfdb, sink, smtp_allowed_recipients="team1@test.bookstore3p.vn")
    assert run(lambda h, c: make(h, c, s).run_once()) == "skipped"
    st = row(ntfdb, blocked)
    assert st[0] == "SKIPPED" and st[4] == "RECIPIENT_NOT_ALLOWED" and st[2] is None and sink.messages == []
    assert "khachhang@bookstore3p.vn" not in " | ".join(r.getMessage() for r in caplog.records if r.name.startswith("bookstore"))
    allowed, _ = insert(ntfdb, email="team1@test.bookstore3p.vn")
    assert run(lambda h, c: make(h, c, s).run_once()) == "sent" and len(sink.messages) == 1
    assert row(ntfdb, allowed)[0] == "SENT"
