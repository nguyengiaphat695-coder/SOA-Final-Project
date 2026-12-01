"""SMTP worker (BR-NTF-07/08/09/15).

One mail per cycle:
  1. CLAIM (short transaction, committed): first sweep (expired-token mails -> CANCELLED, mails stuck after the last
     attempt -> FAILED), then lock ONE due PENDING row with FOR UPDATE SKIP LOCKED whose token has not expired,
     bump attempt_count (the fencing number) and push next_attempt_at forward by the lease (in-flight marker).
     Status and token expiry are therefore re-checked under the row lock immediately before the send.
  2. SEND with smtplib in a thread, no transaction and no lock held during the network call.
  3. RECORD (short transaction): WHERE status = 'PENDING' AND attempt_count = <mine>. A cancel that arrived during
     the send has set CANCELLED, and a worker whose lease expired has lost to a newer attempt: neither is overwritten.
     The link is removed (secret_link = NULL) as soon as the mail leaves PENDING (SENT / FAILED / CANCELLED / SKIPPED).
Delivery is AT LEAST ONCE: a crash after the SMTP server accepted the mail and before RECORD re-sends it after the
lease, with the same Message-ID (fixed per event_key). Never exactly once.
Logs carry the notification id, type and error class only: never the link, token, address, body or credentials.
"""
import asyncio
import logging
import smtplib
import socket
import ssl
from dataclasses import dataclass

from prometheus_client import Counter, Gauge
from sqlalchemy import text

from app.config import Settings
from app.templates import build_message, message_id

log = logging.getLogger("bookstore.notification.worker")

SEND_TOTAL = Counter("notification_send_total", "Mail delivery outcomes", ["type", "outcome"])
STATUS_GAUGE = Gauge("notification_status", "Notifications by status", ["status"])

SWEEP_SQL = text("""
UPDATE notifications
   SET status = CASE WHEN token_expires_at IS NOT NULL AND token_expires_at <= now() THEN 'CANCELLED' ELSE 'FAILED' END,
       last_error = CASE WHEN token_expires_at IS NOT NULL AND token_expires_at <= now() THEN 'TOKEN_EXPIRED' ELSE 'MAX_ATTEMPTS' END,
       secret_link = NULL, next_attempt_at = NULL, updated_at = now()
 WHERE status = 'PENDING'
   AND ((token_expires_at IS NOT NULL AND token_expires_at <= now()) OR (attempt_count >= :max AND next_attempt_at <= now()))
RETURNING id, type, status""")

CLAIM_SQL = text("""
WITH c AS (
    SELECT id FROM notifications
     WHERE status = 'PENDING' AND next_attempt_at <= now() AND attempt_count < :max
       AND (token_expires_at IS NULL OR token_expires_at > now())
     ORDER BY next_attempt_at, created_at
     LIMIT 1
     FOR UPDATE SKIP LOCKED)
UPDATE notifications n
   SET attempt_count = n.attempt_count + 1, next_attempt_at = now() + make_interval(secs => :lease), updated_at = now()
  FROM c WHERE n.id = c.id
RETURNING n.id, n.event_key, n.type, n.recipient_email, n.recipient_name, n.template_data, n.secret_link, n.attempt_count""")

SENT_SQL = text("""UPDATE notifications SET status = 'SENT', sent_at = now(), message_id = :mid, secret_link = NULL,
                          next_attempt_at = NULL, last_error = NULL, updated_at = now()
                    WHERE id = :id AND status = 'PENDING' AND attempt_count = :n RETURNING id""")
FINAL_SQL = text("""UPDATE notifications SET status = :status, last_error = :err, secret_link = NULL, next_attempt_at = NULL,
                           message_id = COALESCE(:mid, message_id), updated_at = now()
                     WHERE id = :id AND status = 'PENDING' AND attempt_count = :n RETURNING id""")
RETRY_SQL = text("""UPDATE notifications SET next_attempt_at = now() + make_interval(secs => :delay), last_error = :err,
                           updated_at = now()
                     WHERE id = :id AND status = 'PENDING' AND attempt_count = :n RETURNING id""")


@dataclass
class Claimed:
    id: object
    event_key: str
    type: str
    recipient_email: str
    recipient_name: str | None
    template_data: dict | str | None
    secret_link: str | None
    attempt_count: int


class PermanentError(Exception):
    pass


class TemporaryError(Exception):
    pass


def _smtp_send(settings: Settings, msg) -> None:
    """Blocking; runs in a thread. Raises PermanentError / TemporaryError with a SAFE message (no address, no body)."""
    if settings.smtp_username and not settings.smtp_starttls:
        raise PermanentError("CONFIG: refusing to send SMTP credentials without STARTTLS")
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout_s) as smtp:
            smtp.ehlo()
            if settings.smtp_starttls:
                smtp.starttls(context=ssl.create_default_context())
                smtp.ehlo()
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            refused = smtp.send_message(msg)
            if refused:
                raise PermanentError("SMTP recipient refused")
    except PermanentError:
        raise
    except smtplib.SMTPRecipientsRefused as exc:
        codes = [c for c, _ in exc.recipients.values()]
        if all(500 <= c < 600 for c in codes):
            raise PermanentError(f"SMTP {codes[0]} recipient refused")
        raise TemporaryError(f"SMTP {codes[0] if codes else '?'} recipient deferred")
    except smtplib.SMTPAuthenticationError as exc:      # configuration problem: retried, alerted through FAILED count
        raise TemporaryError(f"SMTP {exc.smtp_code} authentication failed")
    except smtplib.SMTPResponseException as exc:
        if 500 <= exc.smtp_code < 600 and exc.smtp_code not in (530, 535):
            raise PermanentError(f"SMTP {exc.smtp_code}")
        raise TemporaryError(f"SMTP {exc.smtp_code}")
    except (smtplib.SMTPException, OSError, socket.timeout, ssl.SSLError) as exc:
        raise TemporaryError(f"SMTP {type(exc).__name__}")


class SmtpWorker:
    def __init__(self, engine, settings: Settings, hooks: dict | None = None):
        self.engine, self.settings = engine, settings
        self.hooks = hooks or {}

    async def _hook(self, name: str, item) -> None:
        fn = self.hooks.get(name)
        if fn:
            r = fn(item)
            if asyncio.iscoroutine(r):
                await r

    async def _exec(self, sql, params) -> bool:
        async with self.engine.begin() as conn:
            return (await conn.execute(sql, params)).first() is not None

    async def claim(self) -> Claimed | None:
        async with self.engine.begin() as conn:
            for _id, ntf_type, status in (await conn.execute(SWEEP_SQL, {"max": self.settings.notify_max_attempts})).all():
                SEND_TOTAL.labels(ntf_type, "expired" if status == "CANCELLED" else "failed").inc()
                log.info("notification %s %s by sweep", _id, status)
            row = (await conn.execute(CLAIM_SQL, {"max": self.settings.notify_max_attempts,
                                                   "lease": self.settings.notify_lease_s})).first()
        return Claimed(*row) if row else None

    def _delay(self, attempt: int) -> float:
        sched = self.settings.retry_schedule
        return sched[min(attempt, len(sched)) - 1]

    async def process(self, item: Claimed) -> str:
        s = self.settings
        params = {"id": item.id, "n": item.attempt_count}
        if not s.smtp_configured:                                   # BR-NTF-08
            ok = await self._exec(FINAL_SQL, {**params, "status": "SKIPPED", "err": "SMTP_NOT_CONFIGURED", "mid": None})
            return self._count(item, "skipped" if ok else "lost")
        if not s.recipient_allowed(item.recipient_email):              # demo guard: never mail outside the team's mailboxes
            ok = await self._exec(FINAL_SQL, {**params, "status": "SKIPPED", "err": "RECIPIENT_NOT_ALLOWED", "mid": None})
            log.info("notification %s type=%s skipped: recipient not in SMTP_ALLOWED_RECIPIENTS", item.id, item.type)
            return self._count(item, "skipped" if ok else "lost")
        data = item.template_data
        if isinstance(data, str):
            import json
            data = json.loads(data)
        try:
            msg = build_message(ntf_type=item.type, event_key=item.event_key, recipient_email=item.recipient_email,
                                recipient_name=item.recipient_name, secret_link=item.secret_link, template_data=data,
                                from_addr=s.smtp_from, from_name=s.smtp_from_name)
        except ValueError:
            ok = await self._exec(FINAL_SQL, {**params, "status": "FAILED", "err": "UNSUPPORTED_TYPE", "mid": None})
            return self._count(item, "failed" if ok else "lost")
        await self._hook("before_send", item)
        try:
            await asyncio.to_thread(_smtp_send, s, msg)
        except PermanentError as exc:
            ok = await self._exec(FINAL_SQL, {**params, "status": "FAILED", "err": str(exc)[:500], "mid": None})
            log.warning("notification %s type=%s permanent failure: %s", item.id, item.type, exc)
            return self._count(item, "failed" if ok else "lost")
        except TemporaryError as exc:
            if item.attempt_count >= s.notify_max_attempts:
                ok = await self._exec(FINAL_SQL, {**params, "status": "FAILED", "err": f"MAX_ATTEMPTS: {exc}"[:500], "mid": None})
                outcome = "failed"
            else:
                ok = await self._exec(RETRY_SQL, {**params, "delay": self._delay(item.attempt_count), "err": str(exc)[:500]})
                outcome = "retry"
            log.warning("notification %s type=%s attempt=%s temporary failure: %s", item.id, item.type, item.attempt_count, exc)
            return self._count(item, outcome if ok else "lost")
        await self._hook("after_send", item)
        ok = await self._exec(SENT_SQL, {**params, "mid": message_id(item.event_key, s.smtp_from)})
        # not ok = cancelled or re-claimed while we were sending; the SMTP server may already have the mail (BR-NTF-15 limit)
        return self._count(item, "sent" if ok else "sent_unrecorded")

    def _count(self, item: Claimed, outcome: str) -> str:
        SEND_TOTAL.labels(item.type, outcome).inc()
        log.info("notification %s type=%s attempt=%s outcome=%s", item.id, item.type, item.attempt_count, outcome)
        return outcome

    async def run_once(self) -> str | None:
        item = await self.claim()
        if item is None:
            return None
        return await self.process(item)

    async def run_forever(self, stop: asyncio.Event) -> None:
        while not stop.is_set():
            try:
                outcome = await self.run_once()
            except Exception as exc:
                log.error("notification worker cycle failed: %s", type(exc).__name__)
                outcome = None
            if outcome is None:
                try:
                    await asyncio.wait_for(stop.wait(), timeout=self.settings.notify_idle_s)
                except asyncio.TimeoutError:
                    pass


async def refresh_status_metrics(engine) -> None:
    async with engine.connect() as conn:
        rows = (await conn.execute(text("SELECT status, count(*) FROM notifications GROUP BY status"))).all()
    seen = {status: n for status, n in rows}
    for status in ("PENDING", "SENT", "FAILED", "SKIPPED", "CANCELLED"):
        STATUS_GAUGE.labels(status).set(seen.get(status, 0))
