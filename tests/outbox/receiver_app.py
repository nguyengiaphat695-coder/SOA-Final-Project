"""Sample RECEIVING services for outbox tests.

/internal/test/natural/{dest}/{aggregate} — the contract REAL business receivers follow (BR-OBX-03, ERD):
  idempotent by a natural key (event_key UNIQUE) + conditional state transition (only forward: rank < new rank).
  It does NOT require a gap-free aggregate_seq: a destination only receives the events addressed to it, and an
  event SKIPPED by the sender is never delivered. A late duplicate cannot move the state backwards.

/internal/test/events/{aggregate} — STRICT test receiver, valid ONLY because it receives the WHOLE stream of its
aggregates (single destination, nothing skipped): it checks seq == last + 1 to prove sender FIFO. Never copy this
rule into a business service.

Strict receiver contract: idempotent and order-preserving per aggregate.
In ONE transaction (row lock on the aggregate): log the delivery, then
  seq <= applied_seq      -> duplicate (late or repeated): 200, no effect
  seq == applied_seq + 1  -> apply the effect once (effects.event_id UNIQUE), applied_seq = seq: 200
  seq >  applied_seq + 1  -> 409 NOT_READY (would break order; never expected because the sender is FIFO)
Faults driven by the payload: fail_first_n (503 for the first n deliveries of this event),
commit_then_slow (commit the effect, then answer later than the sender's timeout).
"""
import asyncio
import os
import uuid

from fastapi import Depends, FastAPI, Header, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from bookstore_shared.errors import error_body, install_error_handlers
from bookstore_shared.internal_auth import require_internal_caller
from bookstore_shared.request_context import RequestIdMiddleware, get_request_id

engine = create_async_engine(os.environ["RECEIVER_DB_URL"], pool_size=10, max_overflow=10)
app = FastAPI()
app.add_middleware(RequestIdMiddleware)
install_error_handlers(app)


@app.get("/health")
async def health():
    return {"status": "ok"}


RANK = {"CREATED": 1, "CONFIRMED": 2, "SHIPPED": 3, "DELIVERED": 4}


@app.post("/internal/test/natural/{dest}/{aggregate}")
async def receive_natural(dest: str, aggregate: uuid.UUID, request: Request,
                          caller: str = Depends(require_internal_caller("order-service")),
                          x_event_id: uuid.UUID = Header(alias="X-Event-Id"), x_aggregate_seq: int = Header(alias="X-Aggregate-Seq")):
    body = await request.json()
    a, key, status = str(aggregate), body["event_key"], body["status"]
    async with engine.begin() as c:
        did = (await c.execute(text("""INSERT INTO deliveries (event_id, aggregate_id, seq, request_id, caller, outcome)
                                        VALUES (CAST(:e AS uuid), CAST(:a AS uuid), :s, :r, :c, :d) RETURNING id"""),
                               {"e": str(x_event_id), "a": a, "s": x_aggregate_seq, "r": get_request_id(), "c": caller, "d": dest})).scalar_one()
        n = (await c.execute(text("SELECT count(*) FROM deliveries WHERE event_id = CAST(:e AS uuid)"), {"e": str(x_event_id)})).scalar_one()
        if n <= int(body.get("fail_first_n", 0)):
            return JSONResponse(status_code=503, content=error_body("TEMPORARILY_UNAVAILABLE", "simulated outage"))
        new = (await c.execute(text("""INSERT INTO nk_effects (event_key, dest, aggregate_id, status, seq)
                                        VALUES (:k, :d, CAST(:a AS uuid), :st, :s) ON CONFLICT (event_key) DO NOTHING RETURNING event_key"""),
                               {"k": key, "d": dest, "a": a, "st": status, "s": x_aggregate_seq})).first() is not None
        await c.execute(text("INSERT INTO nk_state (dest, aggregate_id, status, rank) VALUES (:d, CAST(:a AS uuid), 'NONE', 0) ON CONFLICT DO NOTHING"),
                        {"d": dest, "a": a})
        moved = (await c.execute(text("""UPDATE nk_state SET status = :st, rank = :rk
                                          WHERE dest = :d AND aggregate_id = CAST(:a AS uuid) AND rank < :rk RETURNING rank"""),
                                 {"st": status, "rk": RANK[status], "d": dest, "a": a})).first() is not None
    return {"new_effect": new, "state_moved": moved}


@app.post("/internal/test/events/{aggregate}")
async def receive(aggregate: uuid.UUID, request: Request,
                  caller: str = Depends(require_internal_caller("order-service")),
                  x_event_id: uuid.UUID = Header(alias="X-Event-Id"), x_aggregate_seq: int = Header(alias="X-Aggregate-Seq")):
    body = await request.json()
    seq, a = x_aggregate_seq, str(aggregate)
    async with engine.begin() as c:
        await c.execute(text("INSERT INTO applied (aggregate_id, applied_seq) VALUES (CAST(:a AS uuid), 0) ON CONFLICT DO NOTHING"), {"a": a})
        applied = (await c.execute(text("SELECT applied_seq FROM applied WHERE aggregate_id = CAST(:a AS uuid) FOR UPDATE"), {"a": a})).scalar_one()
        did = (await c.execute(text("""INSERT INTO deliveries (event_id, aggregate_id, seq, request_id, caller)
                                        VALUES (CAST(:e AS uuid), CAST(:a AS uuid), :s, :r, :c) RETURNING id"""),
                               {"e": str(x_event_id), "a": a, "s": seq, "r": get_request_id(), "c": caller})).scalar_one()
        n = (await c.execute(text("SELECT count(*) FROM deliveries WHERE event_id = CAST(:e AS uuid)"), {"e": str(x_event_id)})).scalar_one()
        if n <= int(body.get("fail_first_n", 0)):
            outcome = "fail_503"
        elif seq <= applied:
            outcome = "duplicate"
        elif seq > applied + 1:
            outcome = "not_ready"
        else:
            await c.execute(text("INSERT INTO effects (event_id, aggregate_id, seq) VALUES (CAST(:e AS uuid), CAST(:a AS uuid), :s)"),
                            {"e": str(x_event_id), "a": a, "s": seq})
            await c.execute(text("UPDATE applied SET applied_seq = :s WHERE aggregate_id = CAST(:a AS uuid)"), {"s": seq, "a": a})
            outcome = "applied"
        await c.execute(text("UPDATE deliveries SET outcome = :o WHERE id = :id"), {"o": outcome, "id": did})
    if outcome == "fail_503":
        return JSONResponse(status_code=503, content=error_body("TEMPORARILY_UNAVAILABLE", "simulated outage"))
    if outcome == "not_ready":
        return JSONResponse(status_code=409, content=error_body("NOT_READY", "earlier event not applied yet"))
    if outcome == "applied" and body.get("commit_then_slow") and n == 1:
        await asyncio.sleep(float(body["commit_then_slow"]))      # committed, but the answer arrives after the sender gave up
    return {"outcome": outcome}
