"""Demo accounts (BR-AUTH-11). Idempotent.

Documented exception to "never mark an account verified without the e-mail flow": ONLY the two fixed seed accounts
below are created e-mail verified. An EXISTING row with a seed e-mail is marked verified only when it is provably the
seed account (expected role AND the configured seed password matches); a person who registered that e-mail is never
verified, and no role is ever changed by the seed. The seed addresses are illustrative (not real mailboxes) and must
not be used as evidence of real Gmail delivery.
"""
import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.security import hash_password, verify_password

ADMIN_EMAIL = "admin@bookstore3p.vn"
CUSTOMER_EMAIL = "khachhang@bookstore3p.vn"
log = logging.getLogger("bookstore.auth.seed")


async def _ensure_user(db: AsyncSession, email: str, full_name: str, phone: str, password: str, role: str) -> tuple:
    row = (await db.execute(text("SELECT id, role, password_hash, email_verified_at FROM users WHERE email = :e"), {"e": email})).first()
    if row is not None:
        user_id, current_role, password_hash, verified_at = row
        if current_role != role or not verify_password(password, password_hash):
            log.warning("seed: an account with a reserved seed e-mail is not the seed account; left unchanged (role=%s)", current_role)
            return user_id, False
        if verified_at is None:
            await db.execute(text("UPDATE users SET email_verified_at = clock_timestamp(), updated_at = clock_timestamp() WHERE id = :id"),
                             {"id": str(user_id)})
        return user_id, False
    new_id = (await db.execute(text("""
        INSERT INTO users (email, password_hash, full_name, phone, role, email_verified_at)
        VALUES (:e, :p, :n, :ph, :r, now()) RETURNING id"""),
        {"e": email, "p": hash_password(password), "n": full_name, "ph": phone, "r": role})).scalar_one()
    return new_id, True


async def seed_auth_data(db: AsyncSession) -> None:
    settings = get_settings()
    async with db.begin():
        await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('auth-seed', 0))"))   # two replicas starting
        await _ensure_user(db, ADMIN_EMAIL, "Quản trị viên BookStore3P", "0901000001", settings.seed_admin_password, "admin")
        customer_id, created = await _ensure_user(db, CUSTOMER_EMAIL, "Nguyễn Minh Anh", "0909123456",
                                                  settings.seed_customer_password, "customer")
        if created:
            await db.execute(text("""
                INSERT INTO addresses (user_id, recipient_name, recipient_phone, province, ward, street_address, is_default)
                VALUES (:u, 'Nguyễn Minh Anh', '0909123456', 'Thành phố Hồ Chí Minh', 'Phường Tân Mỹ', '19 Nguyễn Hữu Thọ', true),
                       (:u, 'Trần Bảo Ngọc', '0912888999', 'Thành phố Đà Nẵng', 'Phường Hải Châu', '120 Bạch Đằng', false)"""),
                {"u": str(customer_id)})
