"""Passwords, opaque tokens, JWT and the current-user dependency.

Opaque tokens (e-mail verification, password reset, refresh) are `secrets.token_urlsafe(32)` (32 random bytes) and
only their SHA-256 hex digest is stored (BR-AUTH-03, ERD 7.1). Raw values never reach a log.
"""
import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database import get_db
from bookstore_shared.auth import decode_access_token
from bookstore_shared.errors import ApiError

bearer_scheme = HTTPBearer(auto_error=False)

# Used when the e-mail is unknown so that "no such account" and "wrong password" cost the same bcrypt time.
DUMMY_HASH = bcrypt.hashpw(b"bookstore3p-dummy-password-1", bcrypt.gensalt()).decode()


def hash_password(raw_password: str) -> str:
    return bcrypt.hashpw(raw_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(raw_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(raw_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:                      # > 72 bytes or malformed hash
        return False


def new_opaque_token() -> str:
    return secrets.token_urlsafe(32)


def sha256_hex(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def keyed_hash(value: str) -> str:
    """HMAC for login_attempts (e-mail, IP): not reversible by a plain dictionary attack on a leaked table."""
    key = hashlib.sha256(("login-attempts:" + get_settings().jwt_secret_key).encode()).digest()
    return hmac.new(key, value.encode("utf-8"), hashlib.sha256).hexdigest()


USER_COLUMNS = "id, email, password_hash, full_name, phone, role, is_active, email_verified_at, password_changed_at, created_at"


@dataclass
class UserRow:
    id: uuid.UUID
    email: str
    password_hash: str
    full_name: str
    phone: str | None
    role: str
    is_active: bool
    email_verified_at: datetime | None
    password_changed_at: datetime
    created_at: datetime

    @property
    def email_verified(self) -> bool:
        return self.email_verified_at is not None

    def view(self) -> dict:
        return {"id": self.id, "full_name": self.full_name, "email": self.email, "phone": self.phone, "role": self.role,
                "is_active": self.is_active, "email_verified": self.email_verified, "created_at": self.created_at}


async def load_user(db: AsyncSession, user_id, *, lock: bool = False) -> UserRow | None:
    sql = f"SELECT {USER_COLUMNS} FROM users WHERE id = :id" + (" FOR UPDATE" if lock else "")
    row = (await db.execute(text(sql), {"id": str(user_id)})).first()
    return UserRow(*row) if row else None


def create_access_token(user: UserRow) -> tuple[str, int]:
    """BR-AUTH-06: 15 minutes; user id, role, e-mail, verification state, display name."""
    settings = get_settings()
    expires_in = settings.access_token_minutes * 60
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "email": user.email,
        "email_verified": user.email_verified,
        "name": user.full_name,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm), expires_in


async def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
                           db: AsyncSession = Depends(get_db)) -> UserRow:
    """JWT signature/expiry, then the CURRENT account state from auth_db (a locked account is refused at once)."""
    settings = get_settings()
    principal = decode_access_token(credentials.credentials if credentials else None, settings.jwt_secret_key, settings.jwt_algorithm)
    user = await load_user(db, principal.user_id)
    await db.rollback()                     # end the read transaction; handlers open their own
    if user is None:
        raise ApiError(401, "INVALID_TOKEN", "Token không hợp lệ hoặc đã hết hạn")
    if not user.is_active:
        raise ApiError(403, "ACCOUNT_LOCKED", "Tài khoản đã bị khóa")
    return user
