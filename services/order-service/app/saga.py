"""Checkout preview (UC10/UC11) and the durable Order Saga (BR-CHK-05/06/10, ARCH 6.1, SEQ-02/03).

    step 0  S9 checkout profile (Auth) + S1 lookup (Catalog)    nothing written yet -> errors need no compensation
    TX1     idempotency key, cart lock, order CREATING with the address/e-mail snapshot      (commit)
    2..5    S2 reserve (same id on retry) -> voucher -> S3 fee -> compare with what the customer saw
    TX2     WHERE status = 'CREATING': lines, totals, voucher redemption, cart lines removed + unlocked, idempotency
            COMPLETED, outbox events                                                           (commit)
    TX-F    WHERE status = 'CREATING': FAILED, idempotency FAILED, cart unlocked, outbox RELEASE_RESERVATION (commit)
    7       VNPay only: S4 create attempt after commit; failure leaves the order PENDING_PAYMENT without link (BR-CHK-07)

TX2 and TX-F are conditional updates of the same order row, so exactly one of them wins — also against the recovery
worker (REC-01), which runs the same TX-F. No database transaction or lock is held across a network call. The stock
release is always an outbox event written in the TX-F transaction, never a best-effort HTTP call.
"""
import asyncio
import datetime as dt
import hashlib
import json
import logging
import os
import secrets
import time
import uuid

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app import cart as cartmod
from app import clients, events, vouchers
from app.config import get_settings
from bookstore_shared.errors import ApiError
from bookstore_shared.provinces import canonical

log = logging.getLogger("bookstore.order.saga")
ORDER_COLUMNS = ("id, order_code, user_id, customer_email, status, payment_method, payment_status, subtotal, discount_amount, shipping_fee, "
                 "total_amount, recipient_name, recipient_phone, province, ward, street_address, legacy_district, payment_deadline_at, "
                 "counted_attempt_id, counted_attempt_amount, cancel_reason_code, cancel_note, delivered_at, created_at, updated_at")
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class SagaFailure(Exception):
    def __init__(self, status: int, code: str, message: str, details=None, reason: str | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details
        self.reason = reason or code


class LostToRecovery(Exception):
    pass


def new_order_code() -> str:
    return f"BS{dt.datetime.now(dt.timezone.utc):%Y%m%d}-" + "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))


def allowed_methods(total: int | None) -> list[dict]:
    """BR-CHK-09: COD always; VNPay only when available and total >= 5.000 VND."""
    s = get_settings()
    vnpay = {"method": "VNPAY", "allowed": True, "reason": None, "message": None}
    if not s.vnpay_checkout_enabled:
        vnpay.update(allowed=False, reason="VNPAY_NOT_AVAILABLE", message="Thanh toán VNPay chưa mở ở giai đoạn này; hiện chỉ hỗ trợ thanh toán khi nhận hàng (COD)")
    elif total is not None and total < s.vnpay_min_total:
        vnpay.update(allowed=False, reason="BELOW_MINIMUM", message="Đơn dưới 5.000đ chỉ hỗ trợ thanh toán khi nhận hàng")
    return [{"method": "COD", "allowed": True, "reason": None, "message": None}, vnpay]


def method_allowed(method: str, total: int | None) -> dict:
    return next(m for m in allowed_methods(total) if m["method"] == method)


# ------------------------------------------------------------------ step 0 helpers (no state written)
async def checkout_profile(user_id, address_id) -> tuple[dict, str]:
    try:
        ans = await clients.checkout_profile(user_id, address_id)
    except clients.Unavailable:
        raise ApiError(503, "AUTH_UNAVAILABLE", "Không kiểm tra được tài khoản lúc này, vui lòng thử lại")
    if ans.status == 422:
        raise ApiError(422, "ADDRESS_NOT_FOUND", "Địa chỉ giao hàng không tồn tại hoặc không thuộc tài khoản")
    if ans.status == 404:
        raise ApiError(401, "INVALID_TOKEN", "Tài khoản không tồn tại")
    if ans.status != 200:
        raise ApiError(503, "AUTH_UNAVAILABLE", "Không kiểm tra được tài khoản lúc này, vui lòng thử lại")
    p = ans.body
    if not p["is_active"]:
        raise ApiError(403, "ACCOUNT_LOCKED", "Tài khoản đã bị khóa")
    if not p["email_verified"]:
        raise ApiError(403, "EMAIL_NOT_VERIFIED", "Cần xác minh email trước khi đặt hàng")
    province = canonical(p["address"]["province"])
    if province is None:          # legacy province name (before 01/07/2025): never guessed
        raise ApiError(422, "ADDRESS_NEEDS_UPDATE", "Địa chỉ dùng tên tỉnh/thành cũ; vui lòng cập nhật theo 34 tỉnh/thành hiện hành",
                       {"address_id": p["address"]["address_id"]})
    return p, province


async def lookup(book_ids) -> dict:
    try:
        return await clients.lookup_books(book_ids)
    except clients.Unavailable:
        raise ApiError(503, "CATALOG_UNAVAILABLE", "Danh mục sách tạm thời gián đoạn, vui lòng thử lại")


async def shipping_fee(province: str, item_count: int, after_discount: int) -> dict:
    try:
        ans = await clients.shipping_quote(province, item_count, after_discount)
    except clients.Unavailable:
        raise SagaFailure(503, "SHIPPING_UNAVAILABLE", "Không tính được phí vận chuyển lúc này, vui lòng thử lại")
    if ans.status == 422:
        raise SagaFailure(422, "ADDRESS_NEEDS_UPDATE", "Địa chỉ cần cập nhật tỉnh/thành theo danh sách hiện hành")
    if ans.status != 200:
        raise SagaFailure(503, "SHIPPING_UNAVAILABLE", "Không tính được phí vận chuyển lúc này, vui lòng thử lại")
    return ans.body


def address_view(p: dict, province: str) -> dict:
    a = p["address"]
    return {"address_id": a["address_id"], "recipient_name": a["recipient_name"], "recipient_phone": a["recipient_phone"], "province": province,
            "ward": a["ward"], "street_address": a["street_address"], "legacy_district": a.get("legacy_district"),
            "address_version": a["address_version"]}


# ------------------------------------------------------------------ preview (holds nothing, BR-VOU-08)
async def preview(db, user_id, address_id, voucher_code: str | None) -> dict:
    p, province = await checkout_profile(user_id, address_id)
    async with db.begin():
        _, lines = await cartmod.cart_lines(db, user_id)
    if not lines:
        raise ApiError(409, "CART_NOT_READY", "Giỏ hàng trống")
    books = await lookup([l["book_id"] for l in lines])
    pr = cartmod.priced(lines, books)
    if not pr["checkout_ready"]:
        raise ApiError(409, "CART_NOT_READY", "Có dòng trong giỏ cần xử lý trước khi đặt hàng",
                       {"lines": [i for i in pr["items"] if i["line_status"] != "OK"]})
    subtotal = pr["subtotal"]
    async with db.begin():
        vres = await vouchers.evaluate(db, voucher_code, user_id, subtotal)
    if vouchers.blocking(vres):
        raise ApiError(422, "VOUCHER_INVALID", vouchers.REASONS_VI[vres["reason"]], {"reason": vres["reason"]})
    try:
        q = await shipping_fee(province, pr["total_items"], subtotal - vres["discount"])
    except SagaFailure as f:
        raise ApiError(f.status, f.code, f.message)
    total = subtotal - vres["discount"] + q["fee"]
    return {"address": address_view(p, province), "address_version": p["address"]["address_version"],
            "lines": [{"book_id": i["book_id"], "title": i["book"]["title"], "isbn13": i["book"]["isbn13"], "cover_url": i["book"]["cover_url"],
                       "quantity": i["quantity"], "unit_price": i["unit_price"], "line_total": i["line_total"]} for i in pr["items"]],
            "subtotal": subtotal, "discount": vres["discount"], "shipping_fee": q["fee"], "shipping": {"zone": q["zone"], "eta_days": q["eta_days"],
            "free_shipping": q["free_shipping"]}, "total": total, "allowed_methods": allowed_methods(total),
            "voucher_status": vouchers.status_view(vres)}


# ------------------------------------------------------------------ Saga
def request_hash(body: dict) -> str:
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def parse_fault(header: str | None) -> tuple[str | None, float]:
    if not header or not get_settings().test_faults_enabled:
        return None, 0.0
    name, _, value = header.partition(":")
    return name.strip(), float(value or 0)


async def tx_fail(db_factory, order_id, reason: str) -> bool:
    """TX-F (also used by the recovery worker). Returns False when the order was no longer CREATING."""
    async with db_factory() as db:
        async with db.begin():
            row = (await db.execute(text("""UPDATE orders SET status = 'FAILED', updated_at = now()
                                             WHERE id = :o AND status = 'CREATING' RETURNING id, order_code"""), {"o": str(order_id)})).first()
            if row is None:
                return False
            await db.execute(text("""INSERT INTO order_status_history (order_id, from_status, to_status, actor_type, reason)
                                     VALUES (:o, 'CREATING', 'FAILED', 'SYSTEM', :r)"""), {"o": str(order_id), "r": reason[:500]})
            await db.execute(text("UPDATE idempotency_keys SET status = 'FAILED', updated_at = now() WHERE order_id = :o"), {"o": str(order_id)})
            await db.execute(text("""UPDATE carts SET checkout_order_id = NULL, checkout_locked_at = NULL, updated_at = now()
                                      WHERE checkout_order_id = :o"""), {"o": str(order_id)})
            # safe even if nothing was reserved: Catalog leaves a tombstone that refuses a late reserve (BR-INV-08)
            await events.emit(db, order_id, "RELEASE_RESERVATION", "catalog", {"reservation_id": str(order_id), "reason": "CHECKOUT_FAILED"})
    log.info("order %s FAILED (%s)", order_id, reason)
    return True


async def create_order(db_factory, user_id, body: dict, idem_key: str, client_ip: str, fault_header: str | None) -> tuple[int, dict]:
    s = get_settings()
    started = time.monotonic()
    fault, fault_arg = parse_fault(fault_header)
    voucher_code = vouchers.normalize_code(body.get("voucher_code"))
    seen = body["seen"]
    seen_lines = {str(l["book_id"]): {"quantity": int(l["quantity"]), "unit_price": int(l["unit_price"])} for l in seen["lines"]}
    canonical_body = {"address_id": str(body["address_id"]), "address_version": body["address_version"], "payment_method": body["payment_method"],
                      "voucher_code": voucher_code, "lines": sorted([[b, v["quantity"], v["unit_price"]] for b, v in seen_lines.items()]),
                      "discount": int(seen["discount"]), "shipping_fee": int(seen["shipping_fee"])}
    h = request_hash(canonical_body)

    async with db_factory() as db:                          # fast replay path, no lock, before calling anyone
        async with db.begin():
            row = (await db.execute(text("""SELECT status, request_hash, response_status, response_body FROM idempotency_keys
                                              WHERE user_id = :u AND idempotency_key = :k"""), {"u": str(user_id), "k": idem_key})).first()
    if row is not None:
        if row[1] != h:
            raise ApiError(409, "IDEMPOTENCY_CONFLICT", "Khóa idempotency đã dùng cho một yêu cầu khác")
        if row[0] == "COMPLETED":
            return row[2], row[3]
        if row[0] == "IN_PROGRESS":
            raise ApiError(409, "CHECKOUT_IN_PROGRESS", "Yêu cầu đặt hàng này đang được xử lý")

    method = body["payment_method"]
    if not method_allowed(method, None)["allowed"]:
        m = method_allowed(method, None)
        raise ApiError(422, "PAYMENT_METHOD_NOT_ALLOWED", m["message"], {"reason": m["reason"]})

    # ---- step 0: Auth profile + Catalog lookup; nothing exists yet, so failures need no compensation
    profile, province = await checkout_profile(user_id, body["address_id"])
    if profile["address"]["address_version"] != body["address_version"]:
        raise ApiError(409, "CHECKOUT_CHANGED", "Địa chỉ giao hàng đã thay đổi sau khi xem trước",
                       {"changes": ["address"], "address": address_view(profile, province)})
    books = await lookup(list(seen_lines))
    bad = [{"book_id": b, "line_status": cartmod.line_status(books.get(b), v["quantity"])} for b, v in seen_lines.items()
           if cartmod.line_status(books.get(b), v["quantity"]) != "OK"]
    if bad:
        raise ApiError(409, "CART_NOT_READY", "Có dòng trong giỏ cần xử lý trước khi đặt hàng", {"lines": bad})
    if fault == "sleep_after_lookup":
        await asyncio.sleep(fault_arg)

    # ---- TX1
    order_id = uuid.uuid4()
    async with db_factory() as db:
        async with db.begin():
            idem = (await db.execute(text("""INSERT INTO idempotency_keys (user_id, idempotency_key, request_hash)
                                              VALUES (:u, :k, :h) ON CONFLICT (user_id, idempotency_key) DO NOTHING RETURNING id"""),
                                     {"u": str(user_id), "k": idem_key, "h": h})).first()
            if idem is None:
                cur = (await db.execute(text("""SELECT id, status, request_hash, response_status, response_body FROM idempotency_keys
                                                  WHERE user_id = :u AND idempotency_key = :k FOR UPDATE"""),
                                        {"u": str(user_id), "k": idem_key})).one()
                if cur[2] != h:
                    raise ApiError(409, "IDEMPOTENCY_CONFLICT", "Khóa idempotency đã dùng cho một yêu cầu khác")
                if cur[1] == "COMPLETED":
                    return cur[3], cur[4]
                if cur[1] == "IN_PROGRESS":
                    raise ApiError(409, "CHECKOUT_IN_PROGRESS", "Yêu cầu đặt hàng này đang được xử lý")
                idem_id = cur[0]                      # FAILED: this request (and only this one, row locked) runs a NEW Saga
            else:
                idem_id = idem[0]
            cart = (await db.execute(text("SELECT id, checkout_order_id FROM carts WHERE user_id = :u FOR UPDATE"), {"u": str(user_id)})).first()
            if cart is None:
                raise ApiError(409, "CART_NOT_READY", "Giỏ hàng trống")
            if cart[1] is not None:
                raise ApiError(409, "CHECKOUT_IN_PROGRESS", "Đang có một lần đặt hàng khác của bạn được xử lý")
            current = {r[0]: r[1] for r in (await db.execute(text("SELECT book_id::text, quantity FROM cart_items WHERE cart_id = :c"),
                                                             {"c": cart[0]})).all()}
            if current != {b: v["quantity"] for b, v in seen_lines.items()}:
                raise ApiError(409, "CHECKOUT_CHANGED", "Giỏ hàng đã thay đổi sau khi xem trước",
                               {"changes": ["cart"], "lines": [{"book_id": b, "quantity": q} for b, q in current.items()]})
            a = profile["address"]
            for _ in range(5):
                code = new_order_code()
                try:
                    async with db.begin_nested():
                        await db.execute(text("""
                            INSERT INTO orders (id, order_code, user_id, customer_email, status, payment_method, recipient_name, recipient_phone,
                                                province, ward, street_address, legacy_district)
                            VALUES (:id, :code, :u, :email, 'CREATING', :m, :rn, :rp, :pv, :w, :st, :ld)"""),
                            {"id": str(order_id), "code": code, "u": str(user_id), "email": profile["email"], "m": method,
                             "rn": a["recipient_name"], "rp": a["recipient_phone"], "pv": province, "w": a["ward"], "st": a["street_address"],
                             "ld": a.get("legacy_district")})
                    break
                except IntegrityError:
                    continue
            await db.execute(text("""INSERT INTO order_status_history (order_id, from_status, to_status, actor_type, actor_id, reason)
                                     VALUES (:o, NULL, 'CREATING', 'CUSTOMER', :u, 'Bắt đầu đặt hàng')"""), {"o": str(order_id), "u": str(user_id)})
            await db.execute(text("UPDATE carts SET checkout_order_id = :o, checkout_locked_at = now() WHERE id = :c"),
                             {"o": str(order_id), "c": cart[0]})
            await db.execute(text("""UPDATE idempotency_keys SET status = 'IN_PROGRESS', order_id = :o, response_status = NULL,
                                            response_body = NULL, updated_at = now() WHERE id = :i"""), {"o": str(order_id), "i": idem_id})
    lines = [{"book_id": b, "quantity": v["quantity"]} for b, v in sorted(seen_lines.items())]

    # ---- steps 2..5 (no transaction open); any failure -> TX-F
    try:
        try:
            resv = await clients.reserve(order_id, lines)
            if fault == "crash_after_reserve":
                log.warning("TEST FAULT: process exits right after the reserve was committed by Catalog")
                os._exit(1)
            if fault == "lose_reserve_response":
                raise clients.Unavailable("catalog-service", "TEST_RESPONSE_LOST")
        except clients.Unavailable:
            raise SagaFailure(503, "CATALOG_UNAVAILABLE", "Không giữ được kho lúc này, vui lòng thử lại", reason="RESERVE_UNAVAILABLE")
        if resv.status not in (200, 201):
            code = resv.code or f"HTTP_{resv.status}"
            if resv.status >= 500 or resv.status in (401, 403):
                raise SagaFailure(503, "CATALOG_UNAVAILABLE", "Không giữ được kho lúc này, vui lòng thử lại", reason=f"RESERVE_{code}")
            raise SagaFailure(409, code, (resv.body.get("error") or {}).get("message", "Không giữ được kho"),
                              (resv.body.get("error") or {}).get("details"), reason=f"RESERVE_{code}")
        prices = {i["book_id"]: int(i["unit_price"]) for i in resv.body["items"]}
        subtotal = sum(prices[l["book_id"]] * l["quantity"] for l in lines)
        async with db_factory() as db:
            async with db.begin():
                vres = await vouchers.evaluate(db, voucher_code, user_id, subtotal)
        if vouchers.blocking(vres):
            raise SagaFailure(409, "VOUCHER_INVALID", vouchers.REASONS_VI[vres["reason"]], {"reason": vres["reason"]}, reason=f"VOUCHER_{vres['reason']}")
        q = await shipping_fee(province, sum(l["quantity"] for l in lines), subtotal - vres["discount"])
        total = subtotal - vres["discount"] + q["fee"]
        changes, new_lines = [], []
        for l in lines:
            sl = seen_lines[l["book_id"]]
            new_lines.append({"book_id": l["book_id"], "quantity": l["quantity"], "unit_price": prices[l["book_id"]], "seen_unit_price": sl["unit_price"]})
            if prices[l["book_id"]] != sl["unit_price"]:
                changes.append("price")
        if vres["discount"] != int(seen["discount"]):
            changes.append("discount")
        if q["fee"] != int(seen["shipping_fee"]):
            changes.append("shipping_fee")
        if changes:                                   # increase OR decrease (BR-PRC-02, O-03)
            raise SagaFailure(409, "CHECKOUT_CHANGED", "Giá, giảm giá hoặc phí vận chuyển đã thay đổi; vui lòng xác nhận lại",
                              {"changes": sorted(set(changes)), "lines": new_lines, "discount": vres["discount"], "shipping_fee": q["fee"],
                               "subtotal": subtotal, "total": total}, reason="CHECKOUT_CHANGED")
        m = method_allowed(method, total)
        if not m["allowed"]:
            raise SagaFailure(422, "PAYMENT_METHOD_NOT_ALLOWED", m["message"], {"reason": m["reason"]}, reason="PAYMENT_METHOD_NOT_ALLOWED")
        if fault == "delay_before_tx2":
            await asyncio.sleep(fault_arg)
        if time.monotonic() - started > s.saga_deadline_s:
            raise SagaFailure(503, "CHECKOUT_TIMEOUT", "Đặt hàng quá thời gian xử lý, vui lòng thử lại", reason="SAGA_DEADLINE")

        # ---- TX2
        try:
            status, order = await _tx_success(db_factory, order_id, user_id, method, lines, books, prices, subtotal, vres, q["fee"], total)
            if fault == "error_after_tx2":
                raise RuntimeError("test fault after committed TX2")
        except _VoucherRace as race:
            raise SagaFailure(409, "VOUCHER_INVALID", vouchers.REASONS_VI.get(race.reason, "Mã giảm giá không còn hợp lệ"),
                              {"reason": race.reason}, reason=f"VOUCHER_{race.reason}")
    except SagaFailure as f:
        try:
            await tx_fail(db_factory, order_id, f.reason)
        except Exception:                             # database down: the order stays CREATING, REC-01 will fail it
            log.exception("TX-F could not run for order %s; recovery worker will", order_id)
        raise ApiError(f.status, f.code, f.message, f.details)
    except LostToRecovery:
        raise ApiError(503, "CHECKOUT_ABORTED", "Đơn đặt hàng đã bị hệ thống hủy do quá thời gian; vui lòng gửi lại để đặt đơn mới")
    except Exception as exc:                          # unexpected error after TX1: compensate now instead of waiting for REC-01
        # class name only: a database exception's text carries statement parameters (customer data)
        log.error("unexpected %s in Saga for order %s; compensating", type(exc).__name__, order_id)
        try:
            await tx_fail(db_factory, order_id, "INTERNAL_ERROR")
        except Exception:
            log.exception("TX-F could not run for order %s; recovery worker will", order_id)
        raise

    if method == "VNPAY":                             # step 7, after commit, never inside a transaction
        order["payment_url"] = await _first_attempt(db_factory, order, client_ip, idem_key)
    return status, order


class _VoucherRace(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


async def _tx_success(db_factory, order_id, user_id, method, lines, books, prices, subtotal, vres, fee, total):
    s = get_settings()
    new_status = "CONFIRMED" if method == "COD" else "PENDING_PAYMENT"
    async with db_factory() as db:
        async with db.begin():
            order = (await db.execute(text(f"""
                UPDATE orders SET status = :st, subtotal = :sub, discount_amount = :d, shipping_fee = :f, total_amount = :t,
                                  payment_status = 'UNPAID', updated_at = now(),
                                  payment_deadline_at = CASE WHEN :m = 'VNPAY' THEN now() + make_interval(mins => :w) END
                 WHERE id = :o AND status = 'CREATING' RETURNING {ORDER_COLUMNS}"""),
                {"st": new_status, "sub": subtotal, "d": vres["discount"], "f": fee, "t": total, "m": method, "w": s.payment_window_minutes,
                 "o": str(order_id)})).mappings().first()
            if order is None:
                raise LostToRecovery()
            order = dict(order)
            if vres["applied"]:
                again = await vouchers.evaluate(db, vres["code"], user_id, subtotal, lock=True)      # BR-VOU-09 under the row lock
                if not again["applied"] or again["discount"] != vres["discount"]:
                    raise _VoucherRace(again["reason"] or "CHANGED")
                await vouchers.redeem(db, again, order_id, user_id, "USED" if method == "COD" else "RESERVED")
            for l in lines:
                b = books[l["book_id"]]
                await db.execute(text("""INSERT INTO order_items (order_id, book_id, title_snapshot, isbn_snapshot, authors_snapshot, cover_url_snapshot,
                                                                  unit_price, quantity, line_total)
                                         VALUES (:o, :b, :t, :i, :a, :c, :p, :q, :lt)"""),
                                 {"o": str(order_id), "b": l["book_id"], "t": b["title"], "i": b["isbn13"], "a": ", ".join(b.get("authors") or [])[:500] or None,
                                  "c": b.get("cover_url"), "p": prices[l["book_id"]], "q": l["quantity"], "lt": prices[l["book_id"]] * l["quantity"]})
            await db.execute(text("""INSERT INTO order_status_history (order_id, from_status, to_status, actor_type, reason)
                                     VALUES (:o, 'CREATING', :st, 'SYSTEM', :r)"""),
                             {"o": str(order_id), "st": new_status, "r": "Đặt hàng thành công" if method == "COD" else "Chờ thanh toán VNPay"})
            cart_id = (await db.execute(text("SELECT id FROM carts WHERE checkout_order_id = :o"), {"o": str(order_id)})).scalar_one()
            for l in lines:                            # only what was ordered; lines added meanwhile stay (BR-CART-04)
                await db.execute(text("DELETE FROM cart_items WHERE cart_id = :c AND book_id = :b AND quantity <= :q"),
                                 {"c": cart_id, "b": l["book_id"], "q": l["quantity"]})
                await db.execute(text("UPDATE cart_items SET quantity = quantity - :q, updated_at = now() WHERE cart_id = :c AND book_id = :b"),
                                 {"c": cart_id, "b": l["book_id"], "q": l["quantity"]})
            await db.execute(text("UPDATE carts SET checkout_order_id = NULL, checkout_locked_at = NULL, updated_at = now() WHERE id = :c"),
                             {"c": cart_id})
            response = {"order_id": str(order_id), "order_code": order["order_code"], "status": new_status, "payment_method": method,
                        "payment_status": "UNPAID", "subtotal": subtotal, "discount_amount": vres["discount"], "shipping_fee": fee, "total": total,
                        "payment_deadline_at": order["payment_deadline_at"].isoformat() if order["payment_deadline_at"] else None,
                        "payment_url": None}
            await db.execute(text("""UPDATE idempotency_keys SET status = 'COMPLETED', response_status = 201, response_body = CAST(:b AS jsonb),
                                            updated_at = now() WHERE order_id = :o"""), {"o": str(order_id), "b": json.dumps(response)})
            if method == "COD":                         # sequence of BR-OBX table: COD -> shipment -> ORDER_PLACED
                await events.emit(db, order_id, "CREATE_COD", "payment", {"order_id": str(order_id), "order_code": order["order_code"],
                                                                           "user_id": str(user_id), "amount": total})
                await events.emit(db, order_id, "CREATE_SHIPMENT", "shipping", {
                    "order_id": str(order_id), "order_code": order["order_code"], "user_id": str(user_id),
                    "recipient": {"name": order["recipient_name"], "phone": order["recipient_phone"]},
                    "address": {"province": order["province"], "ward": order["ward"], "street_address": order["street_address"]},
                    "fee": fee, "items_count": sum(l["quantity"] for l in lines)})
            await events.emit(db, order_id, "ORDER_PLACED", "notification", events.mail(order, "ORDER_PLACED"))
    return 201, response


async def _first_attempt(db_factory, order: dict, client_ip: str, idem_key: str) -> str | None:
    """BR-CHK-07 / BR-PAY-15(d): the link is returned only if the order is still PENDING_PAYMENT afterwards."""
    async with db_factory() as db:
        async with db.begin():
            row = (await db.execute(text(f"SELECT {ORDER_COLUMNS} FROM orders WHERE id = :o"), {"o": order["order_id"]})).mappings().one()
    try:
        ans = await clients.create_payment_attempt(dict(row), client_ip, f"{idem_key}:first")
    except clients.Unavailable:
        return None
    if ans.status not in (200, 201):
        return None
    async with db_factory() as db:
        async with db.begin():
            st = (await db.execute(text("SELECT status FROM orders WHERE id = :o"), {"o": order["order_id"]})).scalar_one()
    return ans.body.get("payment_url") if st == "PENDING_PAYMENT" else None


# ------------------------------------------------------------------ REC-01
async def recover_stale(db_factory) -> int:
    s = get_settings()
    async with db_factory() as db:
        async with db.begin():
            ids = [r[0] for r in (await db.execute(text("""SELECT id FROM orders WHERE status = 'CREATING'
                                                            AND created_at < now() - make_interval(secs => :t) ORDER BY created_at LIMIT 20"""),
                                                   {"t": s.recovery_threshold_s})).all()]
    done = 0
    for oid in ids:
        if await tx_fail(db_factory, oid, "RECOVERY: đơn CREATING quá thời hạn (REC-01)"):
            done += 1
    return done
