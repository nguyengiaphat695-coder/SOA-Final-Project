"""Outbox worker as a real OS process, with crash/freeze injection for fault tests.

Env: OUTBOX_DB_URL, RECEIVER_URL, INTERNAL_SERVICE_TOKEN, WORKER_NAME, LEASE, BATCH, TIMEOUT, BACKOFF ("0.2,0.5,1"),
     RUN_SECONDS (max), STOP_WHEN_EMPTY (1/0), FAULT (exit_after_claim | exit_after_send | freeze_before_send | slow_send),
     FAULT_ARG (seconds for freeze/slow). Prints one JSON line with stats at the end (none when it crashes on purpose).
"""
import asyncio
import json
import os
import sys
import time

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from bookstore_shared.http_client import Contract, InternalClient
from bookstore_shared.outbox import HttpEventSender, OutboxWorker

E = os.environ
FAULT, ARG = E.get("FAULT", ""), float(E.get("FAULT_ARG", "0") or 0)
_fired = {"done": False}


def once(fn):
    def hook(ev):
        if not _fired["done"]:
            _fired["done"] = True
            return fn(ev)
    return hook


def crash(_ev):
    print(f"CRASH {FAULT}", flush=True)
    os._exit(3)                       # no cleanup, no record step: like a killed process


def freeze(_ev):
    time.sleep(ARG)                   # blocks the whole process (GC pause / VM stall), lease keeps running


async def main():
    engine = create_async_engine(E["OUTBOX_DB_URL"], pool_size=2, connect_args={"server_settings": {"application_name": E["WORKER_NAME"]}})
    timeout = float(E.get("TIMEOUT", "1"))
    client = InternalClient("order-service", E["INTERNAL_SERVICE_TOKEN"])
    sender = HttpEventSender(client, {d: E["RECEIVER_URL"] for d in ("test-receiver", "payment", "shipping", "notification")},
                             {("test-receiver", "TEST_EVENT"): ("POST", "/internal/test/events/{aggregate}"),
                              **{(d, "NATURAL"): ("POST", f"/internal/test/natural/{d}/{{aggregate}}") for d in ("payment", "shipping", "notification")}},
                             contract=Contract("outbox test", timeout))
    if FAULT == "slow_send":
        inner = sender

        async def sender(ev):
            await asyncio.sleep(ARG)
            return await inner(ev)
    hooks = {"exit_after_claim": {"after_claim": once(crash)}, "exit_after_send": {"after_send": once(crash)},
             "freeze_before_send": {"before_send": once(freeze)}}.get(FAULT, {})
    worker = OutboxWorker(engine, sender, lease_s=float(E.get("LEASE", "4")), batch_size=int(E.get("BATCH", "3")),
                          send_timeout_s=timeout, backoff_s=tuple(float(x) for x in E.get("BACKOFF", "0.2,0.5,1").split(",")), hooks=hooks)
    lost = []
    orig_process = worker.process

    async def timed_process(ev):                  # records why/when a lease was lost (diagnostics in the JSON line)
        t0 = time.monotonic()
        outcome = await orig_process(ev)
        if outcome == "lease_lost":
            async with engine.connect() as c:
                row = (await c.execute(text("SELECT status, attempts, claim_token = CAST(:t AS uuid), locked_until > now() FROM outbox_events WHERE id = :id"),
                                       {"t": str(ev.claim_token), "id": ev.id})).one()
            lost.append({"seq": ev.aggregate_seq, "attempts_at_claim": ev.attempts, "process_s": round(time.monotonic() - t0, 3),
                         "since_claim_s": round(time.monotonic() - claimed_at.get(ev.id, t0), 3),
                         "now_status": row[0], "now_attempts": row[1], "token_still_mine": row[2], "leased_now": row[3]})
        return outcome
    claimed_at = {}
    orig_claim = worker.claim

    async def timed_claim():
        evs = await orig_claim()
        for ev in evs:
            claimed_at[ev.id] = time.monotonic()
        return evs
    worker.process, worker.claim = timed_process, timed_claim
    stats, deadline = {}, time.monotonic() + float(E.get("RUN_SECONDS", "60"))
    while time.monotonic() < deadline:
        s = await worker.run_once()
        for k, v in s.items():
            stats[k] = stats.get(k, 0) + v
        if not s["claimed"]:
            if E.get("STOP_WHEN_EMPTY") == "1":
                async with engine.connect() as c:
                    if not (await c.execute(text("SELECT count(*) FROM outbox_events WHERE status = 'PENDING'"))).scalar_one():
                        break
            await asyncio.sleep(0.05)
    await client.aclose()
    await engine.dispose()
    print(json.dumps({"worker": E["WORKER_NAME"], **stats, **({"lease_lost_detail": lost} if lost else {})}), flush=True)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
