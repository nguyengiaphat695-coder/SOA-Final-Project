"""Archive the legacy Payment data and backfill only supportable states."""

from collections import Counter
from datetime import datetime, timedelta, timezone
import json
import logging
from pathlib import Path
import re
from urllib.parse import parse_qsl, urlsplit
from uuid import UUID

from alembic import context, op

revision = "0003_contract"
down_revision = "0002_expand"
branch_labels = None
depends_on = None

SQL_DIR = Path(__file__).resolve().parents[1] / "sql"
LOG = logging.getLogger("alembic.runtime.migration")
VN_TZ = timezone(timedelta(hours=7))
ATTEMPTS = ("id", "order_id", "order_code", "user_id", "txn_ref", "amount", "status",
            "vnp_create_date", "expires_at", "next_query_at", "created_at", "updated_at")
COD = ("id", "order_id", "order_code", "user_id", "amount", "status", "collected_at",
       "cancelled_at", "created_at", "updated_at")
CANCEL_COMMIT_WINDOW = timedelta(seconds=5)


def _stop(reason):
    raise RuntimeError(f"payment_db contract stopped (no change made): {reason}")


def _cursor():
    if context.is_offline_mode():
        _stop("a live PostgreSQL connection is required to verify the data")
    cursor = op.get_bind().connection.cursor()
    cursor.execute("SET LOCAL TIME ZONE 'UTC'")
    return cursor


def _archive_fingerprints(cursor, payments, logs):
    result = {}
    for table in (payments, logs):
        cursor.execute(f"""
            SELECT count(*), encode(sha256(convert_to(coalesce(
                string_agg(encode(sha256(convert_to(to_jsonb(row)::text, 'UTF8')), 'hex'), '' ORDER BY id),
                ''), 'UTF8')), 'hex')
            FROM {table} AS row
        """)
        result[table] = cursor.fetchone()
    return tuple(result.values())


def _shipping_evidence():
    path = context.get_x_argument(as_dictionary=True).get("payment_shipping_evidence")
    if path is None:
        return {}
    try:
        entries = json.loads(Path(path).read_text(encoding="utf-8"))
        result = {}
        for entry in entries:
            order_id = UUID(entry["order_id"])
            status = entry["status"]
            delivered = datetime.fromisoformat(entry["delivered_at"]) if status == "DELIVERED" else None
            if not isinstance(status, str) or order_id in result or (delivered and delivered.utcoffset() is None):
                raise ValueError
            result[order_id] = (status, delivered)
        return result
    except (OSError, ValueError, KeyError, TypeError):
        _stop("invalid approved Shipping export")


def _vnp_dates(url, txn_ref, amount, created_at):
    parsed = urlsplit(url or "")
    pairs = parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True, max_num_fields=50)
    params = dict(pairs)
    if (len(params) != len(pairs) or params.get("vnp_TxnRef") != txn_ref
            or params.get("vnp_Amount") != str(amount * 100)
            or not re.fullmatch(r"[a-fA-F0-9]{128}", params.get("vnp_SecureHash", ""))):
        raise ValueError
    start, end = params["vnp_CreateDate"], params["vnp_ExpireDate"]
    if not all(re.fullmatch(r"[0-9]{14}", value) for value in (start, end)):
        raise ValueError
    start_at, expires_at = (datetime.strptime(x, "%Y%m%d%H%M%S").replace(tzinfo=VN_TZ) for x in (start, end))
    if expires_at <= max(created_at, start_at):
        raise ValueError
    return start, expires_at


def _cancel_evidence(cursor, table, logs):
    """Legacy wrote status CANCELLED and one CANCEL log (reason order_cancelled) in the same commit.
    Return the log time per COD CANCELLED payment, or the reason the evidence cannot be used."""
    cursor.execute(f"""
        SELECT p.id, p.created_at, p.updated_at,
               count(l.id) FILTER (WHERE l.event_type = 'CANCEL'),
               min(l.created_at) FILTER (WHERE l.event_type = 'CANCEL'),
               coalesce(bool_and(l.raw_payload->>'reason' = 'order_cancelled'
                                 AND l.attempt_id IS NULL AND l.cod_record_id IS NULL AND l.refund_id IS NULL)
                        FILTER (WHERE l.event_type = 'CANCEL'), false),
               count(l.id) FILTER (WHERE l.event_type = 'COD_CONFIRM'),
               max(l.created_at)
        FROM {table} p LEFT JOIN {logs} l ON l.payment_id = p.id
        WHERE p.method = 'COD' AND p.status = 'CANCELLED'
        GROUP BY p.id, p.created_at, p.updated_at
    """)
    result = {}
    for id_, created, updated, cancels, cancel_at, meaning_ok, confirms, last_log in cursor.fetchall():
        if cancels == 0:
            result[id_] = (None, "COD CANCELLED without legacy CANCEL evidence")
        elif (cancels > 1 or not meaning_ok or confirms or last_log != cancel_at or cancel_at < created
              or updated > cancel_at or cancel_at - updated > CANCEL_COMMIT_WINDOW):
            result[id_] = (None, "COD CANCELLED with conflicting CANCEL evidence")
        else:
            result[id_] = (cancel_at, None)
    return result


def _project(cursor, table, logs):
    errors = Counter()
    attempts, cod = [], []
    attempt_orders, cod_orders = set(), set()
    shipping = _shipping_evidence()
    cancel_evidence = _cancel_evidence(cursor, table, logs)
    cursor.execute(f"""
        SELECT id, order_id, order_code, user_id, txn_ref, amount, method, status,
               vnp_transaction_no, payment_url, created_at, updated_at
        FROM {table} ORDER BY id
    """)
    for item in cursor.fetchall():
        (id_, order, code, user, ref, amount, method, status, transaction_no,
         url, created, updated) = item
        if method == "VNPAY" and status in ("PENDING", "FAILED", "CANCELLED", "PAID"):
            if amount < 5000:
                errors["VNPay amount below minimum"] += 1
            if transaction_no and len(transaction_no) > 20:
                errors["oversized VNPay transaction number"] += 1
            if order in attempt_orders:
                errors["additional open attempt for an order"] += 1
            attempt_orders.add(order)
            try:
                start, expires = _vnp_dates(url, ref, amount, created)
            except (ValueError, KeyError, OverflowError):
                errors["invalid signed PAY date fields"] += 1
                continue
            attempts.append((id_, order, code, user, ref, amount, "UNCERTAIN", start, expires, updated, created, updated))
        elif method == "COD" and status in ("COD_PENDING", "CANCELLED", "PAID"):
            if not code or not user or order in cod_orders:
                errors["COD missing owner or duplicate order"] += 1
            cod_orders.add(order)
            collected, cancelled = None, None
            if status == "CANCELLED":
                cancelled, problem = cancel_evidence[id_]
                if problem:
                    errors[problem] += 1
                    continue
            if status == "PAID":
                evidence = shipping.get(order)
                if not evidence:
                    errors["COD PAID without approved Shipping evidence"] += 1
                    continue
                shipment_status, collected = evidence
                if shipment_status == "DELIVERED" and collected >= created:
                    status = "COLLECTED"
                elif shipment_status in {"READY_TO_SHIP", "HANDED_OVER", "IN_TRANSIT", "DELIVERY_FAILED", "RETURNED", "CANCELLED"}:
                    status = "COD_PENDING"
                else:
                    errors["COD PAID with inconclusive Shipping evidence"] += 1
                    continue
            cod.append((id_, order, code, user, amount, status, collected, cancelled, created, updated))
        else:
            errors["unsupported legacy method/status combination"] += 1
    if errors:
        _stop(", ".join(f"{count} {label}" for label, count in sorted(errors.items())))
    for name, columns, rows in (("payment_attempts", ATTEMPTS, attempts), ("cod_records", COD, cod)):
        cursor.execute(f"CREATE TEMP TABLE backfill_{name} (LIKE {name} INCLUDING DEFAULTS) ON COMMIT DROP")
        cursor.executemany(f"INSERT INTO backfill_{name} ({', '.join(columns)}) VALUES "
                           f"({', '.join(['%s'] * len(columns))})", rows)


def _require_empty(cursor, names, reason):
    for name in names:
        cursor.execute(f"SELECT EXISTS (SELECT FROM {name})")
        if cursor.fetchone()[0]:
            _stop(reason)


def upgrade():
    with _cursor() as cursor:
        cursor.execute("LOCK TABLE payments, payment_logs, payment_attempts, cod_records, refunds, outbox_events "
                       "IN ACCESS EXCLUSIVE MODE")
        _require_empty(cursor, ("payment_attempts", "cod_records", "refunds", "outbox_events"),
                       "target tables already contain data")
        before = _archive_fingerprints(cursor, "payments", "payment_logs")
        LOG.info("Payment archive before (payments, logs), (rows, SHA-256): %s", before)
        _project(cursor, "payments", "payment_logs")
        for name in ("payment_attempts", "cod_records"):
            cursor.execute(f"INSERT INTO {name} SELECT * FROM backfill_{name}")
        cursor.execute((SQL_DIR / "0003_contract.sql").read_text(encoding="utf-8"))
        after = _archive_fingerprints(cursor, "legacy_payments", "legacy_payment_logs")
        LOG.info("Payment archive after (payments, logs), (rows, SHA-256): %s", after)
        if before != after:
            _stop("archive fingerprint mismatch")


def downgrade():
    with _cursor() as cursor:
        cursor.execute("LOCK TABLE legacy_payments, legacy_payment_logs, payment_attempts, cod_records, refunds, "
                       "outbox_events, payment_logs, payment_attempt_requests IN ACCESS EXCLUSIVE MODE")
        reason = "downgrade refused: use the approved backup/restore procedure"
        _require_empty(cursor, ("refunds", "outbox_events", "payment_logs", "payment_attempt_requests"), reason)
        try:
            _project(cursor, "legacy_payments", "legacy_payment_logs")
        except RuntimeError:
            _stop(reason)
        for name in ("payment_attempts", "cod_records"):
            cursor.execute(f"""SELECT EXISTS (
                (SELECT * FROM {name} EXCEPT ALL SELECT * FROM backfill_{name})
                UNION ALL
                (SELECT * FROM backfill_{name} EXCEPT ALL SELECT * FROM {name})
            )""")
            if cursor.fetchone()[0]:
                _stop(reason)
        cursor.execute("DELETE FROM payment_attempts; DELETE FROM cod_records")
        cursor.execute((SQL_DIR / "0003_contract_down.sql").read_text(encoding="utf-8"))
