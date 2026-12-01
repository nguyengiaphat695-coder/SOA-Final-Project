"""P6-01 outbox fault and concurrency tests with REAL processes: worker processes, a uvicorn receiver over HTTP,
PostgreSQL 16. Emission order (aggregate_seq) is compared with the order effects are APPLIED at the receiver."""
import asyncio
import collections
import random
import time
import uuid

from sqlalchemy.ext.asyncio import create_async_engine

from bookstore_shared.outbox import OutboxWorker

from .conftest import append_events, finish, q, start_worker


def receiver_report(dbs):
    effects = q(dbs["receiver"]["sync"], "select aggregate_id, seq, event_id from effects order by apply_no")
    deliveries = q(dbs["receiver"]["sync"], "select event_id, outcome, request_id, caller from deliveries order by id")
    by_agg = collections.defaultdict(list)
    for a, s, _ in effects:
        by_agg[a].append(s)
    return effects, deliveries, by_agg


def outbox_rows(dbs):
    return q(dbs["outbox"]["sync"], "select event_id, aggregate_id, aggregate_seq, status, attempts, claim_token, completed_at from outbox_events")


def test_1000_events_50_aggregates_two_worker_processes(dbs, receiver):
    random.seed(7)
    aggs = [uuid.uuid4() for _ in range(50)]
    events = []
    for i in range(1000):
        p = {"n": i}
        r = random.random()
        if r < 0.08:
            p["fail_first_n"] = 1                 # receiver answers 503 once
        elif r < 0.10:
            p["fail_first_n"] = 2
        elif r < 0.12:
            p["commit_then_slow"] = 1.5           # receiver commits, answer arrives after the 1 s timeout
        events.append((aggs[i % 50], p))
    append_events(dbs, events, "load")
    cfg = dict(LEASE=10, BATCH=5, TIMEOUT=1, BACKOFF="0.2,0.5,1", STOP_WHEN_EMPTY=1, RUN_SECONDS=240)
    started = time.monotonic()
    w1, w2 = start_worker(dbs, receiver, "w1", **cfg), start_worker(dbs, receiver, "w2", **cfg)
    (c1, s1, e1), (c2, s2, e2) = finish(w1, 300), finish(w2, 300)
    elapsed = time.monotonic() - started
    assert (c1, c2) == (0, 0), (e1[-500:], e2[-500:])
    rows = outbox_rows(dbs)
    assert len(rows) == 1000 and {r[3] for r in rows} == {"DISPATCHED"} and all(r[5] is None and r[6] for r in rows)
    effects, deliveries, by_agg = receiver_report(dbs)
    # every event had exactly one business effect
    assert len(effects) == 1000 and len({e[2] for e in effects}) == 1000
    # emission order == applied order inside every aggregate
    seq_of = {r[0]: (r[1], r[2]) for r in rows}
    assert all(seqs == list(range(1, 21)) for seqs in by_agg.values()) and len(by_agg) == 50
    assert all(seq_of[e[2]] == (e[0], e[1]) for e in effects)
    outcomes = collections.Counter(d[1] for d in deliveries)
    assert outcomes["applied"] == 1000 and outcomes["not_ready"] == 0          # FIFO never violated
    assert outcomes["duplicate"] >= 1 and outcomes["fail_503"] >= 1             # faults really happened
    assert {d[3] for d in deliveries} == {"order-service"}
    assert all(d[2].startswith("load-") for d in deliveries)                      # X-Request-ID carried from the writer
    assert s1.get("dispatched", 0) > 0 and s2.get("dispatched", 0) > 0
    print({"elapsed_s": round(elapsed, 1), "deliveries": len(deliveries), **outcomes, "w1": s1, "w2": s2})


def test_worker_dies_after_claim_before_http(dbs, receiver):
    append_events(dbs, [(uuid.uuid4(), {})])
    code, _, _ = finish(start_worker(dbs, receiver, "dies", FAULT="exit_after_claim", LEASE=15, BATCH=1, TIMEOUT=1, RUN_SECONDS=10))
    assert code == 3
    [(status, attempts, leased)] = q(dbs["outbox"]["sync"], "select status, attempts, locked_until > now() from outbox_events")
    assert (status, attempts, leased) == ("PENDING", 1, True)

    async def claim_before_expiry():
        engine = create_async_engine(dbs["outbox"]["async"])

        async def unexpected_send(_event):
            raise AssertionError("The lease probe must not send HTTP")

        try:
            worker = OutboxWorker(engine, unexpected_send)
            return await worker.claim()
        finally:
            await engine.dispose()

    # Probe with a separate DB connection without timing a cold Python subprocess startup against the lease.
    assert asyncio.run(claim_before_expiry()) == []
    [(remaining,)] = q(dbs["outbox"]["sync"], "select extract(epoch from locked_until - clock_timestamp()) from outbox_events")
    assert remaining > 0
    time.sleep(float(remaining) + 0.05)
    # The rescue request has no fault injected. Give it the normal 5 s HTTP deadline so this lease test does not
    # also impose a 1 s response budget (run 1 recorded an UPSTREAM_TIMEOUT on attempt 2).
    code, stats, err = finish(start_worker(dbs, receiver, "rescue", LEASE=7, BATCH=1, TIMEOUT=5, STOP_WHEN_EMPTY=1, RUN_SECONDS=20))
    assert code == 0 and stats.get("dispatched") == 1, (stats, err)
    assert q(dbs["outbox"]["sync"], "select status, attempts from outbox_events") == [("DISPATCHED", 2)], (stats, err)
    effects, deliveries, _ = receiver_report(dbs)
    assert len(effects) == 1 and len(deliveries) == 1                            # nothing was sent before the crash


def test_worker_dies_after_http_before_recording(dbs, receiver):
    append_events(dbs, [(uuid.uuid4(), {})])
    code, _, _ = finish(start_worker(dbs, receiver, "dies", FAULT="exit_after_send", LEASE=3, BATCH=1, TIMEOUT=1, RUN_SECONDS=10))
    assert code == 3 and q(dbs["outbox"]["sync"], "select status from outbox_events") == [("PENDING",)]
    time.sleep(3.2)
    code, stats, _ = finish(start_worker(dbs, receiver, "rescue", LEASE=3, BATCH=1, TIMEOUT=1, STOP_WHEN_EMPTY=1, RUN_SECONDS=20))
    assert code == 0 and stats["dispatched"] == 1
    effects, deliveries, _ = receiver_report(dbs)
    assert len(effects) == 1 and [d[1] for d in deliveries] == ["applied", "duplicate"]   # re-sent, no second effect


def test_receiver_committed_but_worker_lost_the_answer(dbs, receiver):
    append_events(dbs, [(uuid.uuid4(), {"commit_then_slow": 2.5})])
    code, stats, _ = finish(start_worker(dbs, receiver, "w", LEASE=4, BATCH=1, TIMEOUT=1, BACKOFF="0.3", STOP_WHEN_EMPTY=1, RUN_SECONDS=30))
    assert code == 0 and stats.get("retry") == 1 and stats.get("dispatched") == 1
    effects, deliveries, _ = receiver_report(dbs)
    assert len(effects) == 1 and [d[1] for d in deliveries] == ["applied", "duplicate"]


def test_lease_expires_while_old_worker_is_frozen_late_duplicate_has_no_effect(dbs, receiver):
    agg = uuid.uuid4()
    append_events(dbs, [(agg, {"n": 1})])
    append_events(dbs, [(agg, {"n": 2})])
    frozen = start_worker(dbs, receiver, "frozen", FAULT="freeze_before_send", FAULT_ARG=6, LEASE=2, BATCH=1, TIMEOUT=1,
                          STOP_WHEN_EMPTY=1, RUN_SECONDS=20)
    time.sleep(0.8)                                                                # frozen worker has claimed seq 1
    code_b, stats_b, _ = finish(start_worker(dbs, receiver, "fresh", LEASE=2, BATCH=1, TIMEOUT=1, STOP_WHEN_EMPTY=1, RUN_SECONDS=20))
    after_fresh = sorted(outbox_rows(dbs), key=lambda r: r[2])
    code_a, stats_a, _ = finish(frozen)
    final = sorted(outbox_rows(dbs), key=lambda r: r[2])
    assert code_b == 0 and stats_b["dispatched"] == 2
    assert code_a == 0 and stats_a.get("lease_lost") == 1 and not stats_a.get("dispatched")
    assert [r[3] for r in final] == ["DISPATCHED", "DISPATCHED"] and final == after_fresh       # old worker overwrote nothing
    effects, deliveries, by_agg = receiver_report(dbs)
    assert by_agg[agg] == [1, 2] and len(effects) == 2
    seq_by_event = {r[0]: r[2] for r in final}
    late = [(seq_by_event[d[0]], d[1]) for d in deliveries]
    assert late == [(1, "applied"), (2, "applied"), (1, "duplicate")]           # stale request arrived after seq 2: no effect


def test_slow_sends_with_batches_never_outlive_their_lease(dbs, receiver):
    append_events(dbs, [(uuid.uuid4(), {}) for _ in range(30)])
    # Use the normal HTTP deadline and keep the artificial slowdown at 90% of that deadline.
    cfg = dict(LEASE=18, BATCH=3, TIMEOUT=5, FAULT="slow_send", FAULT_ARG=4.5, STOP_WHEN_EMPTY=1, RUN_SECONDS=120)
    results = [finish(p) for p in (start_worker(dbs, receiver, "slow1", **cfg), start_worker(dbs, receiver, "slow2", **cfg))]
    assert all(code == 0 and stats.get("lease_lost", 0) == 0 for code, stats, _ in results), results
    assert sum(stats.get("claimed", 0) for _, stats, _ in results) == 30, results
    effects, deliveries, _ = receiver_report(dbs)
    assert len(effects) == 30 and len(deliveries) == 30                           # no duplicate delivery at all


# ---------------------------------------------------------------- business-style receivers (P6-01 closure check)
def natural(dest, status, key, **extra):
    return {"_destination": dest, "_event_type": "NATURAL", "event_key": key, "status": status, **extra}


def test_multi_destination_keeps_global_fifo_and_receivers_accept_seq_gaps(dbs, receiver):
    """One aggregate, events for three destinations. Each destination sees only its own events (gaps in aggregate_seq),
    yet the sender keeps FIFO across the whole aggregate: seq 2 is never sent before seq 1 has been accepted."""
    x = uuid.uuid4()
    append_events(dbs, [(x, natural("payment", "CREATED", "pay-created", fail_first_n=2)),
                        (x, natural("shipping", "CREATED", "ship-created")),
                        (x, natural("notification", "CREATED", "mail-created")),
                        (x, natural("payment", "CONFIRMED", "pay-confirmed"))], sequential=True)
    cfg = dict(LEASE=4, BATCH=1, TIMEOUT=1, BACKOFF="0.3,0.3,0.3", STOP_WHEN_EMPTY=1, RUN_SECONDS=30)
    results = [finish(p) for p in (start_worker(dbs, receiver, "m1", **cfg), start_worker(dbs, receiver, "m2", **cfg))]
    assert all(code == 0 for code, _, _ in results)
    seq_of = {r[0]: r[2] for r in outbox_rows(dbs)}
    deliveries = q(dbs["receiver"]["sync"], "select id, event_id, outcome from deliveries order by id")
    by_dest = collections.defaultdict(list)
    for _, eid, dest in deliveries:
        if seq_of[eid] not in by_dest[dest]:
            by_dest[dest].append(seq_of[eid])
    assert dict(by_dest) == {"payment": [1, 4], "shipping": [2], "notification": [3]}
    last_of = {seq_of[eid]: did for did, eid, _ in deliveries}
    first_of = {}
    for did, eid, _ in deliveries:
        first_of.setdefault(seq_of[eid], did)
    assert all(first_of[s + 1] > last_of[s] for s in (1, 2, 3))           # global FIFO across destinations
    assert [r[0] for r in q(dbs["receiver"]["sync"], "select status from nk_state where dest = 'payment'")] == ["CONFIRMED"]
    assert q(dbs["receiver"]["sync"], "select count(*) from nk_effects")[0][0] == 4


def test_skipped_event_leaves_a_gap_and_does_not_block_later_events(dbs, receiver):
    import datetime as dt
    y = uuid.uuid4()
    past = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=5)).isoformat()
    append_events(dbs, [(y, natural("notification", "CREATED", "mail-old", token_expires_at=past, secret_link="https://shop.example/v#token=old")),
                        (y, natural("notification", "CREATED", "mail-new")),
                        (y, natural("notification", "CONFIRMED", "mail-confirmed"))], sequential=True)
    code, stats, _ = finish(start_worker(dbs, receiver, "s1", LEASE=4, BATCH=1, TIMEOUT=1, STOP_WHEN_EMPTY=1, RUN_SECONDS=30))
    assert code == 0 and stats.get("skipped") == 1 and stats.get("dispatched") == 2
    rows = sorted(outbox_rows(dbs), key=lambda r: r[2])
    assert [r[3] for r in rows] == ["SKIPPED", "DISPATCHED", "DISPATCHED"]
    assert "secret_link" not in q(dbs["outbox"]["sync"], "select payload from outbox_events where aggregate_seq = 1")[0][0]
    delivered = sorted(r[0] for r in q(dbs["receiver"]["sync"], "select seq from deliveries"))
    assert delivered == [2, 3]                                               # seq 1 never reaches the receiver
    assert q(dbs["receiver"]["sync"], "select status from nk_state")[0][0] == "CONFIRMED"


def test_late_duplicate_cannot_move_business_state_backwards(dbs, receiver):
    import httpx
    from .conftest import TOKEN
    agg = uuid.uuid4()
    h = {"X-Internal-Token": TOKEN, "X-Service-Name": "order-service"}
    with httpx.Client(base_url=receiver, timeout=5) as c:
        def post(seq, status, key):
            return c.post(f"/internal/test/natural/payment/{agg}", json={"event_key": key, "status": status},
                          headers={**h, "X-Event-Id": str(uuid.uuid5(uuid.NAMESPACE_OID, key)), "X-Aggregate-Seq": str(seq)}).json()
        assert post(1, "CREATED", "k1") == {"new_effect": True, "state_moved": True}
        assert post(2, "CONFIRMED", "k2") == {"new_effect": True, "state_moved": True}
        assert post(1, "CREATED", "k1") == {"new_effect": False, "state_moved": False}     # stale duplicate arrives late
    assert q(dbs["receiver"]["sync"], "select status, rank from nk_state") == [("CONFIRMED", 2)]
    assert q(dbs["receiver"]["sync"], "select count(*) from nk_effects")[0][0] == 2
