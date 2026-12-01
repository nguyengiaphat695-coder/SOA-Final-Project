"""Vouchers (BR-VOU). Validation is shared by preview and Saga; the Saga re-checks under the voucher row lock in TX2.

redeemed_count counts redemptions RESERVED + USED (a RELEASED redemption gives its slot back, exactly once).
"""
import datetime as dt

from sqlalchemy import text

COLUMNS = ("id, code, name, description, discount_type, discount_value, max_discount, min_order_amount, starts_at, ends_at, "
           "usage_limit_total, usage_limit_per_user, redeemed_count, is_active, created_by, updated_by, created_at, updated_at")
REASONS_VI = {
    "NOT_FOUND": "Mã giảm giá không tồn tại", "INACTIVE": "Mã giảm giá đã tắt", "NOT_STARTED": "Mã giảm giá chưa đến thời gian áp dụng",
    "EXPIRED": "Mã giảm giá đã hết hạn", "MIN_ORDER_NOT_MET": "Chưa đạt giá trị đơn tối thiểu", "USAGE_LIMIT_REACHED": "Mã giảm giá đã hết lượt",
    "USER_LIMIT_REACHED": "Bạn đã dùng hết lượt của mã này", "ZERO_DISCOUNT": "Mức giảm sau làm tròn bằng 0 nên mã không được áp dụng",
}


def normalize_code(code: str | None) -> str | None:
    return code.strip().upper() if code and code.strip() else None


def discount_for(v: dict, subtotal: int) -> int:
    """BR-VOU-04: only on goods; PERCENT rounded down and capped; FIXED = value; never >= subtotal."""
    if v["discount_type"] == "PERCENT":
        d = subtotal * int(v["discount_value"]) // 100
        if v["max_discount"] is not None:
            d = min(d, int(v["max_discount"]))
    else:
        d = int(v["discount_value"])
    return max(0, min(d, subtotal - 1))


async def load(conn, code: str, *, lock: bool = False) -> dict | None:
    row = (await conn.execute(text(f"SELECT {COLUMNS} FROM vouchers WHERE code = :c" + (" FOR UPDATE" if lock else "")),
                              {"c": code})).mappings().first()
    return dict(row) if row else None


async def evaluate(conn, code: str | None, user_id, subtotal: int, *, lock: bool = False) -> dict:
    """{'code', 'voucher', 'discount', 'reason', 'applied'}; reason None = valid. ZERO_DISCOUNT is not blocking: the
    order is placed without a redemption (AC-VOU-08)."""
    code = normalize_code(code)
    if not code:
        return {"code": None, "voucher": None, "discount": 0, "reason": None, "applied": False}
    v = await load(conn, code, lock=lock)
    now = dt.datetime.now(dt.timezone.utc)
    reason = None
    if v is None:
        reason = "NOT_FOUND"
    elif not v["is_active"]:
        reason = "INACTIVE"
    elif now < v["starts_at"]:
        reason = "NOT_STARTED"
    elif now >= v["ends_at"]:
        reason = "EXPIRED"
    elif subtotal < v["min_order_amount"]:
        reason = "MIN_ORDER_NOT_MET"
    elif v["usage_limit_total"] is not None and v["redeemed_count"] >= v["usage_limit_total"]:
        reason = "USAGE_LIMIT_REACHED"
    else:
        used = (await conn.execute(text("""SELECT count(*) FROM voucher_redemptions WHERE voucher_id = :v AND user_id = :u
                                             AND status IN ('RESERVED','USED')"""), {"v": v["id"], "u": str(user_id)})).scalar_one()
        if used >= v["usage_limit_per_user"]:
            reason = "USER_LIMIT_REACHED"
    discount = 0
    if reason is None:
        discount = discount_for(v, subtotal)
        if discount == 0:
            reason = "ZERO_DISCOUNT"
    return {"code": code, "voucher": v, "discount": discount, "reason": reason, "applied": reason is None}


def blocking(result: dict) -> bool:
    return result["code"] is not None and result["reason"] not in (None, "ZERO_DISCOUNT")


def status_view(result: dict) -> dict | None:
    if result["code"] is None:
        return None
    return {"code": result["code"], "applied": result["applied"], "discount": result["discount"], "reason": result["reason"],
            "message": REASONS_VI.get(result["reason"], "Áp dụng thành công") if result["reason"] else "Áp dụng thành công"}


async def redeem(conn, result: dict, order_id, user_id, status: str) -> None:
    """Inside TX2 after evaluate(lock=True): one redemption per order, counter +1 (BR-VOU-09)."""
    v = result["voucher"]
    await conn.execute(text("""INSERT INTO voucher_redemptions (voucher_id, order_id, user_id, voucher_code, discount_type, discount_value,
                                                                max_discount, discount_amount, status, used_at)
                               VALUES (:v, :o, :u, :c, :t, :val, :mx, :d, :s, CASE WHEN CAST(:s AS VARCHAR(10)) = 'USED' THEN now() END)"""),
                       {"v": v["id"], "o": str(order_id), "u": str(user_id), "c": v["code"], "t": v["discount_type"], "val": v["discount_value"],
                        "mx": v["max_discount"], "d": result["discount"], "s": status})
    await conn.execute(text("UPDATE vouchers SET redeemed_count = redeemed_count + 1, updated_at = now() WHERE id = :v"), {"v": v["id"]})


async def release(conn, order_id) -> bool:
    """RESERVED/USED -> RELEASED exactly once (conditional update), slot given back (BR-VOU-11, AC-VOU-07)."""
    row = (await conn.execute(text("""UPDATE voucher_redemptions SET status = 'RELEASED', released_at = now()
                                       WHERE order_id = :o AND status IN ('RESERVED','USED') RETURNING voucher_id"""),
                              {"o": str(order_id)})).first()
    if row is None:
        return False
    await conn.execute(text("UPDATE vouchers SET redeemed_count = redeemed_count - 1, updated_at = now() WHERE id = :v"), {"v": row[0]})
    return True
