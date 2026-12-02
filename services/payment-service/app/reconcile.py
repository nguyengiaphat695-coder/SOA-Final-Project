"""QueryDR claims, result application and the S5 snapshot."""
import asyncio
from contextlib import suppress
from datetime import timedelta
import logging
from time import monotonic

import httpx
from sqlalchemy import text

from app import attempts, vnpay
from app.config import get_settings
from app.database import AsyncSessionLocal
from bookstore_shared.contracts import QUERYDR_S5_TIMEOUT_S, QUERYDR_TIMEOUT_S, S5_BUDGET_S

logger = logging.getLogger(__name__)
QUERYABLE = """(status IN ('PENDING','UNCERTAIN') OR
                (status IN ('FAILED','EXPIRED') AND review_flag='CONFLICT' AND review_resolved_at IS NULL))"""
READY = """(last_query_at IS NULL OR last_query_at <= clock_timestamp()-interval '30 seconds')
           AND (next_query_at IS NULL OR next_query_at <= clock_timestamp())"""


async def claim(*, attempt_id=None, order_id=None, worker=False):
    """All callers share the same row claim. It releases its lock before opening the HTTP connection."""
    async with AsyncSessionLocal.begin() as db:
        row = (await db.execute(text(f"""
            WITH pick AS (
                SELECT id FROM payment_attempts
                WHERE {QUERYABLE} AND {READY}
                  AND (CAST(:attempt AS uuid) IS NULL OR id=:attempt)
                  AND (CAST(:order AS uuid) IS NULL OR order_id=:order)
                  AND (NOT :worker OR (created_at > clock_timestamp()-interval '7 days'
                       AND (status<>'PENDING' OR expires_at <= clock_timestamp())))
                ORDER BY COALESCE(next_query_at, expires_at),id
                LIMIT 1 FOR UPDATE SKIP LOCKED
            ), stamp AS (SELECT clock_timestamp() AS time)
            UPDATE payment_attempts a SET last_query_at=stamp.time,
                next_query_at=stamp.time + CASE
                  WHEN a.status='PENDING' AND a.expires_at>stamp.time THEN interval '30 seconds'
                  WHEN a.created_at > stamp.time - interval '24 hours' THEN interval '5 minutes'
                  ELSE interval '1 hour' END
            FROM pick,stamp WHERE a.id=pick.id RETURNING a.*
        """), {"attempt": attempt_id, "order": order_id, "worker": worker})).mappings().first()
    return row


async def _provider_call(body, timeout):
    settings = get_settings()
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, trust_env=False) as client:
        async with asyncio.timeout(timeout):
            response = await client.post(settings.vnpay_query_url, json=body)
            response.raise_for_status()
            return vnpay.decode_query_response(response.text)


async def _apply_reply(claimed, params, signature, failure):
    settings = get_settings()
    async with AsyncSessionLocal.begin() as db:
        await attempts.lock(db, f"attempt:{claimed['order_id']}")
        row = await attempts.load(db, claimed["id"], for_update=True)
        now = await attempts.db_now(db)
        code = attempts.observation(params).get("vnp_ResponseCode")
        bound = (signature and params.get("vnp_Command") == "querydr" and bool(params.get("vnp_ResponseId"))
                 and params.get("vnp_TmnCode") == settings.vnpay_tmn_code and params.get("vnp_TxnRef") == row["txn_ref"])
        amount_ok = vnpay.amount_matches(params.get("vnp_Amount", ""), row["amount"])
        if code == "94" and signature and params.get("vnp_Command") == "querydr":
            await db.execute(text("""
                UPDATE payment_attempts SET next_query_at=GREATEST(next_query_at,:retry)
                WHERE id=:id
            """), {"id": row["id"], "retry": now + timedelta(minutes=5)})
        verified = (bound and amount_ok and settings.vnpay_querydr_trusted
                    and (code != "00" or params.get("vnp_TransactionType") == "01"))
        decision = vnpay.classify_query(params, row, now) if verified else vnpay.Decision(vnpay.Result.NO_RESULT)
        note = failure or ("MATCHED" if verified else "UNTRUSTED" if bound and amount_ok else "UNVERIFIED")
        state, received = row["status"], False
        stale = row["last_query_at"] != claimed["last_query_at"] or row["updated_at"] > claimed["last_query_at"]
        if stale and decision.result != vnpay.Result.PAID:
            note = "STALE_RESULT"
        elif decision.result == vnpay.Result.PAID or (row["status"] not in attempts.MONEY and decision.result not in
                                                        (vnpay.Result.NO_RESULT, vnpay.Result.NOT_FINAL)):
            ack, state, note = await attempts.apply(db, row, decision, source="QUERYDR", params=params, now=now)
            received = ack in {"00", "02"}
        elif decision.result == vnpay.Result.NO_RESULT and row["status"] == "PENDING" and now >= row["expires_at"]:
            _, state, _ = await attempts.apply(db, row, decision, source="QUERYDR", params={}, now=now)
        elif verified and decision.result == vnpay.Result.NOT_FINAL:
            received = True
        await attempts.log(db, "QUERYDR", attempt_id=row["id"],
                           payload=attempts.observation(params) if bound else {}, signature=signature,
                           code=code if signature else None, status=state, note=note)
        return ("RESULT" if received else "NO_RESULT"), state


async def query(*, attempt_id=None, order_id=None, worker=False, deadline=None):
    settings = get_settings()
    if not settings.vnpay_configured:
        return "NOT_CONFIGURED", None
    timeout = QUERYDR_S5_TIMEOUT_S if deadline is not None else QUERYDR_TIMEOUT_S
    if deadline is not None and deadline - monotonic() < timeout + 0.5:
        return "SKIPPED_DEADLINE", None
    claimed = await claim(attempt_id=attempt_id, order_id=order_id, worker=worker)
    if claimed is None:
        return "SKIPPED_RATE_LIMIT" if attempt_id or order_id else "IDLE", None
    if deadline is not None and deadline - monotonic() < timeout + 0.4:
        return "SKIPPED_DEADLINE", None
    body = vnpay.query_request(settings, claimed, claimed["last_query_at"])
    params, failure = {}, None
    try:
        params = await _provider_call(body, timeout)
    except (ValueError, TimeoutError, httpx.HTTPError):
        failure = "NO_PROVIDER_RESPONSE"
    signature = vnpay.verify_query_response(params, settings.vnpay_hash_secret)
    return await _apply_reply(claimed, params, signature, failure)


async def snapshot(order_id, outcome):
    async with AsyncSessionLocal.begin() as db:
        await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
        snapshot_at = (await db.execute(text("SELECT now()"))).scalar_one()
        rows = (await db.execute(text("""
            SELECT a.id AS attempt_id,a.txn_ref,a.status,a.amount,a.paid_at,
                   (SELECT e.payload->>'evidence' FROM outbox_events e
                    WHERE e.aggregate_type='ORDER' AND e.aggregate_id=a.order_id
                      AND e.event_type='ATTEMPT_PAID' AND e.payload->>'attempt_id'=a.id::text
                    ORDER BY e.aggregate_seq DESC LIMIT 1) AS evidence
            FROM payment_attempts a WHERE a.order_id=:order
            ORDER BY paid_at NULLS LAST,created_at,id
        """), {"order": order_id})).mappings().all()
        result = []
        for row in rows:
            countable = row["status"] == "PAID" and row["evidence"] in attempts.EVIDENCE and row["paid_at"] is not None
            result.append(dict(row) | {"money_received": row["status"] in attempts.MONEY, "countable": countable})
    return {"order_id": order_id, "snapshot_at": snapshot_at, "querydr": outcome, "attempts": result,
            "has_paid": any(row["money_received"] for row in result),
            "paid_attempt_id": next((row["attempt_id"] for row in result if row["countable"]), None),
            "open_count": sum(row["status"] in attempts.OPEN for row in result)}


async def s5(order_id):
    deadline = monotonic() + S5_BUDGET_S
    async with asyncio.timeout(S5_BUDGET_S):
        outcome, _ = await query(order_id=order_id, deadline=deadline)
        return await snapshot(order_id, outcome)


async def worker_loop(stop):
    while not stop.is_set():
        try:
            outcome, _ = await query(worker=True)
            if outcome not in {"IDLE", "NOT_CONFIGURED"}:
                continue
        except Exception:
            logger.warning("QueryDR worker cycle failed; retrying")
        with suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=5)
