"""P6-01 outbox on PostgreSQL 16, in-process: writer numbering, claiming rules, lease, records, SKIPPED, redaction,
retry, no lock held during the network call, metric labels."""
import asyncio
import datetime as dt
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from bookstore_shared.outbox import (DISPATCH_TOTAL, OutboxWorker, SendResult, append_event, refresh_backlog_metrics)

from .conftest import q


def run(c):
    return asyncio.run(c)


def engine(dbs, name="obx-test-worker"):
    return create_async_engine(dbs["outbox"]["async"], pool_size=4, connect_args={"server_settings": {"application_name": name}})


async def add(eng, agg, payload=None, n=1):
    out = []
    for _ in range(n):
        async with eng.begin() as conn:
            out.append(await append_event(conn, aggregate_type="TEST", aggregate_id=agg, event_type="TEST_EVENT",
                                          destination="test-receiver", payload=payload or {}))
    return out


def ok_sender(calls):
    async def send(ev):
        calls.append(ev)
        return SendResult(True)
    return send


def worker(eng, sender, **kw):
    kw.setdefault("lease_s", 4)
    kw.setdefault("batch_size", 2)
    kw.setdefault("send_timeout_s", 1)
    kw.setdefault("backoff_s", (0.2, 0.5, 1.0))
    return OutboxWorker(eng, sender, **kw)


# ------------------------------------------------------------------ writer
def test_concurrent_appends_get_contiguous_sequence_and_rollbacks_do_not_consume(dbs):
    agg = uuid.uuid4()

    async def go():
        eng = engine(dbs)

        async def one(i):
            async with eng.connect() as conn:
                tx = await conn.begin()
                await append_event(conn, aggregate_type="TEST", aggregate_id=agg, event_type="TEST_EVENT", destination="d", payload={"i": i})
                await asyncio.sleep(0.01)
                await (tx.rollback() if i % 5 == 0 else tx.commit())
        await asyncio.gather(*(one(i) for i in range(30)))
        await eng.dispose()
    run(go())
    seqs = [r[0] for r in q(dbs["outbox"]["sync"], "select aggregate_seq from outbox_events where aggregate_id = %s order by 1", (agg,))]
    assert seqs == list(range(1, 25))              # 30 attempts, 6 rolled back -> exactly 1..24, no gap, no duplicate


def test_append_outside_transaction_is_refused(dbs):
    async def go():
        eng = engine(dbs)
        async with eng.connect() as conn:
            with pytest.raises(RuntimeError):
                await append_event(conn, aggregate_type="T", aggregate_id=uuid.uuid4(), event_type="E", destination="d", payload={})
        await eng.dispose()
    run(go())


# ------------------------------------------------------------------ claiming
def test_two_workers_race_for_the_same_event_only_one_wins(dbs):
    async def go():
        e1, e2 = engine(dbs, "w1"), engine(dbs, "w2")
        await add(e1, uuid.uuid4())
        w1, w2 = worker(e1, ok_sender([])), worker(e2, ok_sender([]))
        wins = []
        for _ in range(30):
            a, b = await asyncio.gather(w1.claim(), w2.claim())
            wins.append(len(a) + len(b))
            async with e1.begin() as c:                               # make it claimable again for the next round
                await c.execute(text("update outbox_events set locked_until = now() - interval '1 second'"))
        await e1.dispose()
        await e2.dispose()
        return wins
    assert run(go()) == [1] * 30


def test_head_leased_or_not_due_blocks_its_whole_aggregate(dbs):
    x, y = uuid.uuid4(), uuid.uuid4()

    async def go():
        eng = engine(dbs)
        await add(eng, x, n=2)
        await add(eng, y)
        a = worker(eng, ok_sender([]), batch_size=1)
        b = worker(eng, ok_sender([]), batch_size=2)
        first = await a.claim()                                        # oldest due head: x seq 1
        second = await b.claim()                                       # x seq 2 must NOT be taken
        async with eng.begin() as c:                                   # x seq 1 failed, retry in 2 s, lease released
            await c.execute(text("update outbox_events set claim_token = null, locked_until = null, next_attempt_at = now() + interval '2 seconds' "
                                 "where aggregate_id = :x and aggregate_seq = 1"), {"x": x})
        third = await b.claim()                                        # head not due -> still nothing for x
        await asyncio.sleep(2.2)
        fourth = await b.claim()
        await eng.dispose()
        return first, second, third, fourth
    first, second, third, fourth = run(go())
    assert [(e.aggregate_id, e.aggregate_seq) for e in first] == [(x, 1)]
    assert [(e.aggregate_id, e.aggregate_seq) for e in second] == [(y, 1)]
    assert third == []
    assert [(e.aggregate_id, e.aggregate_seq) for e in fourth] == [(x, 1)]


def test_stale_worker_cannot_overwrite_and_renewal_detects_lost_lease(dbs):
    async def go():
        eng = engine(dbs)
        await add(eng, uuid.uuid4())
        old = worker(eng, ok_sender([]), lease_s=2, batch_size=1)
        new = worker(eng, ok_sender([]), lease_s=2, batch_size=1)
        [ev_old] = await old.claim()
        await asyncio.sleep(2.2)                                       # lease expired, old worker "paused"
        [ev_new] = await new.claim()
        assert ev_new.claim_token != ev_old.claim_token
        lost = await old.process(ev_old)                               # renewal fails -> not sent, nothing written
        done = await new.process(ev_new)
        await eng.dispose()
        return lost, done
    assert run(go()) == ("lease_lost", "dispatched")
    rows = q(dbs["outbox"]["sync"], "select status, attempts, claim_token from outbox_events")
    assert rows == [("DISPATCHED", 2, None)]


# ------------------------------------------------------------------ records
def test_expired_token_mail_is_skipped_not_sent_and_link_removed(dbs):
    calls = []

    async def go():
        eng = engine(dbs)
        past = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1)).isoformat()
        await add(eng, uuid.uuid4(), {"secret_link": "https://shop.test/verify-email.html#token=abc", "token_expires_at": past, "type": "EMAIL_VERIFICATION"})
        stats = await worker(eng, ok_sender(calls)).run_once()
        await eng.dispose()
        return stats
    assert run(go()) == {"claimed": 1, "skipped": 1}
    assert calls == []
    status, payload, done = q(dbs["outbox"]["sync"], "select status, payload, completed_at is not null from outbox_events")[0]
    assert status == "SKIPPED" and done and "secret_link" not in payload and payload["type"] == "EMAIL_VERIFICATION"


def test_dispatched_event_has_sensitive_link_removed(dbs):
    async def go():
        eng = engine(dbs)
        future = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=24)).isoformat()
        await add(eng, uuid.uuid4(), {"secret_link": "https://shop.test/verify-email.html#token=abc", "token_expires_at": future, "user": "u1"})
        await worker(eng, ok_sender([])).run_once()
        await eng.dispose()
    run(go())
    status, payload = q(dbs["outbox"]["sync"], "select status, payload from outbox_events")[0]
    assert status == "DISPATCHED" and "secret_link" not in payload and payload["user"] == "u1"


def test_failures_are_retried_with_backoff_and_never_dropped(dbs):
    results = [SendResult(False, "UPSTREAM_TIMEOUT"), SendResult(False, "HTTP 422 VALIDATION_ERROR", contract_error=True),
               SendResult(False, "UPSTREAM_ERROR"), SendResult(True)]

    async def send(ev):
        return results.pop(0)

    async def go():
        eng = engine(dbs)
        await add(eng, uuid.uuid4())
        w = worker(eng, send)
        gaps, outcomes = [], []
        while results:
            s = await w.run_once()
            outcomes += [k for k in s if k != "claimed"]
            row = q(dbs["outbox"]["sync"], "select status, extract(epoch from next_attempt_at - now()), last_error, attempts from outbox_events")[0]
            gaps.append(row)
            if row[0] == "PENDING":
                await asyncio.sleep(max(0, float(row[1])) + 0.05)
        await eng.dispose()
        return gaps, outcomes
    gaps, outcomes = run(go())
    assert outcomes == ["retry", "contract_error", "retry", "dispatched"]
    assert [round(float(g[1]), 1) for g in gaps[:3]] == pytest.approx([0.2, 0.5, 1.0], abs=0.15)
    assert [g[2] for g in gaps[:3]] == ["UPSTREAM_TIMEOUT", "HTTP 422 VALIDATION_ERROR", "UPSTREAM_ERROR"]
    assert gaps[-1][0] == "DISPATCHED" and gaps[-1][3] == 4


def test_no_transaction_or_lock_is_held_during_the_network_call(dbs):
    seen = []

    async def send(ev):
        seen.append(q(dbs["outbox"]["sync"], """
            select count(*) filter (where a.state like 'idle in transaction%%'),
                   count(l.*) filter (where l.relation = 'outbox_events'::regclass)
              from pg_stat_activity a left join pg_locks l on l.pid = a.pid
             where a.application_name = 'obx-lock-probe'""")[0])
        await asyncio.sleep(0.2)
        return SendResult(True)

    async def go():
        eng = engine(dbs, "obx-lock-probe")
        await add(eng, uuid.uuid4(), n=1)
        await add(eng, uuid.uuid4(), n=1)
        s = await worker(eng, send).run_once()
        await eng.dispose()
        return s
    assert run(go())["dispatched"] == 2
    assert seen == [(0, 0), (0, 0)]


def test_batch_must_fit_inside_lease():
    with pytest.raises(ValueError):
        OutboxWorker(None, ok_sender([]), lease_s=30, batch_size=10, send_timeout_s=5)   # 10 x 5 s > 30 s
    with pytest.raises(ValueError):
        OutboxWorker(None, ok_sender([]), lease_s=5.5, batch_size=1, send_timeout_s=5)     # 1 x (5 + 1) > 5.5
    OutboxWorker(None, ok_sender([]), lease_s=30, batch_size=5, send_timeout_s=5)


def test_metrics_have_no_identifier_labels(dbs):
    async def go():
        eng = engine(dbs)
        await add(eng, uuid.uuid4(), n=3)
        await add(eng, uuid.uuid4(), n=1)
        await worker(eng, ok_sender([])).run_once()
        seen = await refresh_backlog_metrics(eng)
        await eng.dispose()
        return seen
    seen = run(go())
    assert seen["test-receiver"][0] == 2
    from prometheus_client import REGISTRY
    names = {"outbox_dispatch_total", "outbox_backlog", "outbox_oldest_pending_age_seconds"}
    labels = {k for m in REGISTRY.collect() if m.name in names | {"outbox_dispatch"} for s in m.samples for k in s.labels}
    assert labels <= {"destination", "outcome"}
    assert DISPATCH_TOTAL.labels("test-receiver", "dispatched")._value.get() >= 2
