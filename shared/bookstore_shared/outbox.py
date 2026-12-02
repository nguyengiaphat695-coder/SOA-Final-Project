"""Transactional outbox (BR-OBX-01…08, MICROSERVICES_ARCHITECTURE.md 6.2). Table: outbox_events (ERD).

Writer — append_event() inside the business transaction:
    the aggregate is serialised with pg_advisory_xact_lock(hash(aggregate)) and the event gets
    aggregate_seq = MAX + 1 while that lock is held, so two transactions on the same aggregate can never take the
    same number and numbers follow commit order. Events are never deleted, so MAX never goes back.

Worker — OutboxWorker.run_once(), one cycle:
    1. CLAIM (short transaction, committed): the head of every aggregate (lowest aggregate_seq among its
       PENDING events, excluding explicitly deferred destinations during the Order transition). If that head
       is leased by someone else or not yet due, the aggregate is skipped — a later eligible
       event is never sent before an earlier one. Each claimed event gets its own claim_token and a lease.
    2. For each claimed event: RENEW the lease (conditional on claim_token) right before sending, so a slow batch
       cannot outlive its leases; if the renewal fails the event belongs to another worker and is not sent.
    3. SEND over HTTP with no transaction and no lock open (sender has its own short timeout < lease).
    4. RECORD (short transaction): DISPATCHED / SKIPPED / retry-with-backoff, always
       WHERE claim_token = <mine> AND status = 'PENDING' — a worker whose lease was taken over cannot overwrite.
Crash anywhere = the lease expires and another worker claims again. Delivery is AT LEAST ONCE (never exactly once):
receivers must be idempotent and must apply effects in aggregate order (BR-OBX-03).
"""
import asyncio
import datetime as dt
import json
import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from prometheus_client import Counter, Gauge
from sqlalchemy import text

from .request_context import get_request_id

log = logging.getLogger("bookstore.outbox")

DISPATCH_TOTAL = Counter("outbox_dispatch_total", "Outbox events by delivery outcome", ["destination", "outcome"])
BACKLOG = Gauge("outbox_backlog", "PENDING outbox events", ["destination"])
OLDEST_AGE = Gauge("outbox_oldest_pending_age_seconds", "Age of the oldest PENDING outbox event", ["destination"])

DEFAULT_BACKOFF = (2, 10, 60, 120, 300, 600)       # seconds; capped at 10 minutes, never gives up (BR-OBX-05)
SENSITIVE_KEYS = ("secret_link",)                   # removed when the event leaves the queue (BR-OBX-07)


# ------------------------------------------------------------------ writer
async def append_event(conn, *, aggregate_type: str, aggregate_id, event_type: str, destination: str,
                       payload: dict[str, Any]) -> tuple[uuid.UUID, int]:
    """Must run inside the caller's open business transaction (AsyncConnection or AsyncSession)."""
    if hasattr(conn, "in_transaction") and not conn.in_transaction():
        raise RuntimeError("append_event must be called inside the business transaction")
    body = dict(payload)
    meta = dict(body.pop("_meta", {}) or {})
    meta.setdefault("request_id", get_request_id())
    body["_meta"] = meta
    await conn.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": f"outbox:{aggregate_type}:{aggregate_id}"})
    row = (await conn.execute(text("""
        INSERT INTO outbox_events (aggregate_type, aggregate_id, aggregate_seq, event_type, destination, payload)
        SELECT CAST(:t AS varchar), CAST(:id AS uuid), COALESCE(MAX(aggregate_seq), 0) + 1, CAST(:et AS varchar),
               CAST(:dest AS varchar), CAST(:payload AS jsonb)
          FROM outbox_events WHERE aggregate_type = CAST(:t AS varchar) AND aggregate_id = CAST(:id AS uuid)
        RETURNING event_id, aggregate_seq"""),
        {"t": aggregate_type, "id": str(aggregate_id), "et": event_type, "dest": destination,
         "payload": json.dumps(body, ensure_ascii=False, default=str)})).one()
    return row[0], row[1]


# ------------------------------------------------------------------ worker
@dataclass
class OutboxEvent:
    id: int
    event_id: uuid.UUID
    aggregate_type: str
    aggregate_id: uuid.UUID
    aggregate_seq: int
    event_type: str
    destination: str
    payload: dict
    attempts: int
    claim_token: uuid.UUID

    def __post_init__(self):
        if isinstance(self.payload, str):          # asyncpg returns jsonb as text without a codec
            self.payload = json.loads(self.payload)

    @property
    def body(self) -> dict:
        return {k: v for k, v in self.payload.items() if k != "_meta"}

    @property
    def request_id(self) -> str | None:
        return (self.payload.get("_meta") or {}).get("request_id")


@dataclass
class SendResult:
    ok: bool
    error: str = ""
    contract_error: bool = False     # 4xx other than 409 NOT_READY: kept and retried, but alerted
    terminal: bool = False           # receiver gave a final business refusal (e.g. RESERVATION_CONSUMED): the event
                                     # leaves the queue as SKIPPED with the reason kept in last_error, never as success


Sender = Callable[[OutboxEvent], Awaitable[SendResult]]

CLAIM_TEMPLATE = """
WITH heads AS (
    SELECT DISTINCT ON (aggregate_type, aggregate_id) id, destination, next_attempt_at, locked_until
      FROM outbox_events
     WHERE status = 'PENDING'{deferred_filter}
     ORDER BY aggregate_type, aggregate_id, aggregate_seq
), picked AS (
    SELECT id FROM heads
     WHERE next_attempt_at <= now() AND (locked_until IS NULL OR locked_until < now()){destination_filter}
     ORDER BY next_attempt_at, id
     LIMIT :batch
)
UPDATE outbox_events o
   SET claim_token = gen_random_uuid(), locked_until = now() + make_interval(secs => :lease), attempts = o.attempts + 1
  FROM picked
 WHERE o.id = picked.id AND o.status = 'PENDING'
   -- A concurrent retry can clear the lease and postpone delivery while this UPDATE waits on the row.
   AND o.next_attempt_at <= now() AND (o.locked_until IS NULL OR o.locked_until < now())
RETURNING o.id, o.event_id, o.aggregate_type, o.aggregate_id, o.aggregate_seq, o.event_type, o.destination, o.payload,
          o.attempts, o.claim_token"""
CLAIM_SQL = text(CLAIM_TEMPLATE.format(deferred_filter="", destination_filter=""))
RENEW_SQL = text("""UPDATE outbox_events SET locked_until = now() + make_interval(secs => :lease)
                     WHERE id = :id AND claim_token = :tok AND status = 'PENDING' RETURNING id""")
DONE_SQL = text("""UPDATE outbox_events
                      SET status = :status, completed_at = now(), claim_token = NULL, locked_until = NULL, last_error = NULL,
                          payload = payload - CAST(:keys AS text[])
                    WHERE id = :id AND claim_token = :tok AND status = 'PENDING' RETURNING id""")
TERMINAL_SQL = text("""UPDATE outbox_events
                          SET status = 'SKIPPED', completed_at = now(), claim_token = NULL, locked_until = NULL, last_error = :err,
                              payload = payload - CAST(:keys AS text[])
                        WHERE id = :id AND claim_token = :tok AND status = 'PENDING' RETURNING id""")
RETRY_SQL = text("""UPDATE outbox_events
                       SET next_attempt_at = now() + make_interval(secs => :delay), last_error = :err,
                           claim_token = NULL, locked_until = NULL
                     WHERE id = :id AND claim_token = :tok AND status = 'PENDING' RETURNING id""")


class OutboxWorker:
    """FIFO per aggregate. Only explicitly deferred destinations are excluded when selecting its head (D-47).

    If destinations is supplied, only those destinations can be claimed. A disabled destination that is
    not deferred still blocks its aggregate when it is the head. Auth uses unrestricted aggregate FIFO.
    """

    def __init__(self, engine, sender: Sender, *, lease_s: float = 30.0, batch_size: int = 5, send_timeout_s: float = 5.0,
                 backoff_s: tuple = DEFAULT_BACKOFF, sensitive_keys: tuple = SENSITIVE_KEYS,
                 hooks: dict[str, Callable[[OutboxEvent], Any]] | None = None,
                 destinations=None, deferred_destinations=()):
        # Worst case every send in the batch hits its timeout and each event also pays its own claim/renew/record
        # round trips (budget 1 s per event): the whole batch must still finish inside the lease.
        if batch_size < 1 or batch_size * (send_timeout_s + 1.0) > lease_s:
            raise ValueError("lease_s must be >= batch_size * (send_timeout_s + 1) (a batch must never outlive its leases)")
        worst = getattr(sender, "max_duration_s", None)
        if worst is not None and worst > send_timeout_s:
            raise ValueError(f"sender may take {worst}s (retries included) but send_timeout_s is {send_timeout_s}s")
        self.engine, self.sender = engine, sender
        self.lease_s, self.batch_size, self.backoff_s = lease_s, batch_size, backoff_s
        self.sensitive_keys = list(sensitive_keys)
        self.hooks = hooks or {}
        self.destinations = sorted(destinations) if destinations is not None else None
        self.deferred_destinations = sorted(deferred_destinations)
        if self.deferred_destinations and (self.destinations is None or set(self.destinations) & set(self.deferred_destinations)):
            raise ValueError("Deferred destinations must be excluded from the enabled destinations")
        deferred_filter = " AND destination <> ALL(CAST(:deferred AS text[]))" if self.deferred_destinations else ""
        dest_filter = " AND destination = ANY(CAST(:dests AS text[]))" if self.destinations is not None else ""
        self.claim_sql = (text(CLAIM_TEMPLATE.format(deferred_filter=deferred_filter, destination_filter=dest_filter))
                          if deferred_filter or dest_filter else CLAIM_SQL)

    async def _hook(self, name: str, ev: OutboxEvent) -> None:
        fn = self.hooks.get(name)
        if fn:
            r = fn(ev)
            if asyncio.iscoroutine(r):
                await r

    async def claim(self) -> list[OutboxEvent]:
        async with self.engine.begin() as conn:
            params = {"batch": self.batch_size, "lease": self.lease_s}
            if self.destinations is not None:
                params["dests"] = self.destinations
            if self.deferred_destinations:
                params["deferred"] = self.deferred_destinations
            rows = (await conn.execute(self.claim_sql, params)).all()
        return [OutboxEvent(*r) for r in rows]

    async def _exec(self, sql, params) -> bool:
        async with self.engine.begin() as conn:
            return (await conn.execute(sql, params)).first() is not None

    @staticmethod
    def token_expired(ev: OutboxEvent) -> bool:
        exp = ev.payload.get("token_expires_at")
        if not exp:
            return False
        when = dt.datetime.fromisoformat(str(exp).replace("Z", "+00:00"))
        if when.tzinfo is None:
            when = when.replace(tzinfo=dt.timezone.utc)
        return when <= dt.datetime.now(dt.timezone.utc)

    def _delay(self, attempts: int) -> float:
        return self.backoff_s[min(attempts, len(self.backoff_s)) - 1]

    async def process(self, ev: OutboxEvent) -> str:
        if self.token_expired(ev):
            ok = await self._exec(DONE_SQL, {"status": "SKIPPED", "keys": self.sensitive_keys, "id": ev.id, "tok": ev.claim_token})
            outcome = "skipped" if ok else "lease_lost"
            DISPATCH_TOTAL.labels(ev.destination, outcome).inc()
            return outcome
        if not await self._exec(RENEW_SQL, {"lease": self.lease_s, "id": ev.id, "tok": ev.claim_token}):
            DISPATCH_TOTAL.labels(ev.destination, "lease_lost").inc()
            return "lease_lost"
        await self._hook("before_send", ev)
        started = time.monotonic()
        try:
            result = await self.sender(ev)
        except Exception as exc:                         # sender bugs must not lose the event
            result = SendResult(False, f"sender error: {type(exc).__name__}")
        await self._hook("after_send", ev)
        if result.ok:
            ok = await self._exec(DONE_SQL, {"status": "DISPATCHED", "keys": self.sensitive_keys, "id": ev.id, "tok": ev.claim_token})
            outcome = "dispatched" if ok else "lease_lost"
        elif result.terminal:
            ok = await self._exec(TERMINAL_SQL, {"err": result.error[:500], "keys": self.sensitive_keys, "id": ev.id, "tok": ev.claim_token})
            outcome = "terminal" if ok else "lease_lost"
            log.warning("outbox terminal refusal (needs operator review): destination=%s event_type=%s aggregate=%s error=%s",
                        ev.destination, ev.event_type, ev.aggregate_id, result.error[:200])
        else:
            ok = await self._exec(RETRY_SQL, {"delay": self._delay(ev.attempts), "err": result.error[:500], "id": ev.id, "tok": ev.claim_token})
            outcome = ("contract_error" if result.contract_error else "retry") if ok else "lease_lost"
            log.warning("outbox delivery failed: destination=%s event_type=%s attempts=%s outcome=%s error=%s",
                        ev.destination, ev.event_type, ev.attempts, outcome, result.error[:200])
        DISPATCH_TOTAL.labels(ev.destination, outcome).inc()
        log.debug("outbox %s seq=%s %s in %.3fs", ev.event_type, ev.aggregate_seq, outcome, time.monotonic() - started)
        return outcome

    async def run_once(self) -> dict[str, int]:
        events = await self.claim()
        stats: dict[str, int] = {"claimed": len(events)}
        for ev in events:
            await self._hook("after_claim", ev)
            outcome = await self.process(ev)
            stats[outcome] = stats.get(outcome, 0) + 1
        return stats

    async def run_forever(self, stop: asyncio.Event, idle_sleep_s: float = 1.0) -> None:
        while not stop.is_set():
            try:
                stats = await self.run_once()
            except Exception:
                log.exception("outbox cycle failed; retrying")
                stats = {"claimed": 0}
            if not stats["claimed"]:
                try:
                    await asyncio.wait_for(stop.wait(), timeout=idle_sleep_s)
                except asyncio.TimeoutError:
                    pass


async def refresh_backlog_metrics(engine, destinations=()) -> dict[str, tuple[int, float]]:
    """Gauges per destination only (no ids, emails or other PII as labels)."""
    async with engine.connect() as conn:
        rows = (await conn.execute(text("""SELECT destination, count(*), COALESCE(EXTRACT(EPOCH FROM now() - min(created_at)), 0)
                                             FROM outbox_events WHERE status = 'PENDING' GROUP BY destination"""))).all()
    seen = {}
    observed = {dest: (n, float(age)) for dest, n, age in rows}
    for dest in destinations or observed:
        n, age = observed.get(dest, (0, 0.0))
        BACKLOG.labels(dest).set(n)
        OLDEST_AGE.labels(dest).set(age)
        seen[dest] = (n, age)
    return seen


# ------------------------------------------------------------------ HTTP delivery
class HttpEventSender:
    """Delivers events to `/internal/*` endpoints. routes[(destination, event_type)] = (method, path template
    formatted with the event body, e.g. "/internal/reservations/{order_id}/release"); base_urls[destination] = URL."""

    def __init__(self, client, base_urls: dict[str, str], routes: dict[tuple[str, str], tuple[str, str]], contract=None,
                 terminal_codes=frozenset()):
        from .contracts import OUTBOX_SEND
        self.client, self.base_urls, self.routes = client, base_urls, routes
        self.terminal_codes = frozenset(terminal_codes)
        self.contract = contract or OUTBOX_SEND
        self.max_duration_s = self.contract.max_duration_s     # checked against the worker's lease budget

    async def __call__(self, ev: OutboxEvent) -> SendResult:
        from .errors import ApiError
        from .request_context import reset_request_id, set_request_id
        method, path = self.routes[(ev.destination, ev.event_type)]
        url = self.base_urls[ev.destination] + path.format(**ev.body)
        token = set_request_id(ev.request_id or str(ev.event_id))
        try:
            reply = await self.client.call(self.contract, method, url, json=ev.body, upstream=ev.destination,
                                           headers={"X-Event-Id": str(ev.event_id), "X-Aggregate-Seq": str(ev.aggregate_seq)})
        except ApiError as exc:
            return SendResult(False, exc.code)
        finally:
            reset_request_id(token)
        if 200 <= reply.status_code < 300:
            return SendResult(True)
        code = reply.body.get("error", {}).get("code") if isinstance(reply.body, dict) else None
        if reply.status_code == 409 and code == "NOT_READY":
            return SendResult(False, "NOT_READY")
        if code in self.terminal_codes and 400 <= reply.status_code < 500:
            return SendResult(False, f"TERMINAL {reply.status_code} {code}", terminal=True)
        return SendResult(False, f"HTTP {reply.status_code} {code or ''}".strip(), contract_error=True)
