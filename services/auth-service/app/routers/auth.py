"""UC01–UC05: register, verify e-mail, resend, login/refresh/logout, forgot/reset/change password.

Lock order everywhere (BR-AUTH-14): users FOR UPDATE first, then account_tokens / refresh_sessions.
"""
import asyncio

from fastapi import APIRouter, Cookie, Depends, Header, Request, Response, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts import RESET, VERIFY, find_token, issue_token, lock_token
from app.config import get_settings
from app.database import get_db
from app.schemas import (AccessView, ChangePasswordBody, ForgotBody, LoginBody, LoginView, RegisterBody, RegisterView,
                         ResetBody, TokenBody, check_password_policy)
from app.security import (DUMMY_HASH, USER_COLUMNS, UserRow, create_access_token, get_current_user, hash_password,
                          keyed_hash, load_user, new_opaque_token, sha256_hex, verify_password)
from bookstore_shared.errors import ApiError

router = APIRouter(prefix="/api/v1/auth", tags=["Auth"])
COOKIE = "refresh_token"
COOKIE_PATH = "/api/v1/auth"


def _weak_password(value: str) -> None:
    try:
        check_password_policy(value)
    except ValueError as exc:
        raise ApiError(422, "WEAK_PASSWORD", str(exc))


async def _hash(raw: str) -> str:
    return await asyncio.to_thread(hash_password, raw)        # bcrypt is CPU-bound; keep the event loop free


async def _verify(raw: str, hashed: str) -> bool:
    return await asyncio.to_thread(verify_password, raw, hashed)


def _set_refresh_cookie(response: Response, raw: str) -> None:
    # Secure is always set: browsers treat http://localhost as a secure context, so local demos keep working
    # without weakening the cookie for HTTPS (ngrok/production).
    response.set_cookie(COOKIE, raw, max_age=get_settings().refresh_token_days * 86400, path=COOKIE_PATH,
                        httponly=True, secure=True, samesite="strict")


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE, path=COOKIE_PATH, httponly=True, secure=True, samesite="strict")


async def _new_session(db: AsyncSession, user_id, previous_id=None) -> str:
    """created_at uses clock_timestamp() and is kept strictly after password_changed_at (BR-AUTH-14 check)."""
    raw = new_opaque_token()
    await db.execute(text("""
        INSERT INTO refresh_sessions (user_id, token_hash, previous_session_id, created_at, expires_at)
        SELECT u.id, :h, CAST(:prev AS uuid), t.ts, t.ts + make_interval(days => :days)
          FROM users u, LATERAL (SELECT GREATEST(clock_timestamp(), u.password_changed_at + interval '1 microsecond') AS ts) t
         WHERE u.id = :u"""), {"u": str(user_id), "h": sha256_hex(raw), "prev": str(previous_id) if previous_id else None,
                               "days": get_settings().refresh_token_days})
    return raw


async def _revoke_all(db: AsyncSession, user_id, reason: str) -> int:
    res = await db.execute(text("""UPDATE refresh_sessions SET revoked_at = clock_timestamp(), revoke_reason = :r
                                    WHERE user_id = :u AND revoked_at IS NULL"""), {"u": str(user_id), "r": reason})
    return res.rowcount


# ------------------------------------------------------------------ UC01 register
@router.post("/register", response_model=RegisterView, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterBody, db: AsyncSession = Depends(get_db)) -> dict:
    email = body.email.strip().lower()
    password_hash = await _hash(body.password)
    try:
        async with db.begin():
            row = (await db.execute(text(f"""
                INSERT INTO users (email, password_hash, full_name, phone, role)
                VALUES (:e, :p, :n, :ph, 'customer') RETURNING {USER_COLUMNS}"""),
                {"e": email, "p": password_hash, "n": body.full_name.strip(), "ph": body.phone})).one()
            user = UserRow(*row)
            await issue_token(db, user, VERIFY)          # token + mail event in the same transaction (BR-NTF-06)
    except IntegrityError:
        raise ApiError(409, "EMAIL_EXISTS", "Email đã được sử dụng")
    return {"user_id": user.id, "email": user.email, "email_verified": False}


# ------------------------------------------------------------------ UC02 verify / resend
@router.post("/verify-email")
async def verify_email(body: TokenBody, db: AsyncSession = Depends(get_db)) -> dict:
    async with db.begin():
        found = await find_token(db, body.token, VERIFY)
        if found is None:
            raise ApiError(400, "TOKEN_INVALID", "Liên kết xác minh không hợp lệ")
        token_id, user_id = found
        user = await load_user(db, user_id, lock=True)                        # 1. users
        used_at, superseded_at, expired = await lock_token(db, token_id)      # 2. account_tokens
        if user.email_verified:                          # BR-AUTH-03: already verified -> success (AC-AUTH-01)
            return {"email_verified": True, "already_verified": True}
        if used_at is not None:
            raise ApiError(400, "TOKEN_INVALID", "Liên kết xác minh đã được sử dụng")
        if superseded_at is not None:
            raise ApiError(400, "TOKEN_SUPERSEDED", "Liên kết đã được thay bằng thư mới hơn")
        if expired:
            raise ApiError(400, "TOKEN_EXPIRED", "Liên kết xác minh đã hết hạn, vui lòng yêu cầu gửi lại")
        await db.execute(text("UPDATE account_tokens SET used_at = clock_timestamp() WHERE id = :id"), {"id": str(token_id)})
        await db.execute(text("UPDATE users SET email_verified_at = clock_timestamp(), updated_at = clock_timestamp() WHERE id = :id"),
                         {"id": str(user_id)})
    return {"email_verified": True, "already_verified": False}


@router.post("/verify-email/resend", status_code=status.HTTP_202_ACCEPTED)
async def resend_verification(current: UserRow = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> dict:
    async with db.begin():
        user = await load_user(db, current.id, lock=True)
        if user.email_verified:
            raise ApiError(409, "ALREADY_VERIFIED", "Email đã được xác minh")
        # BR-AUTH-04: 1 per 60 s (any token), 5 per day (the registration token, created with the account, excluded)
        last_minute, resends_today = (await db.execute(text("""
            SELECT count(*) FILTER (WHERE t.created_at > now() - interval '60 seconds'),
                   count(*) FILTER (WHERE t.created_at > now() - interval '24 hours' AND t.created_at > u.created_at)
              FROM account_tokens t JOIN users u ON u.id = t.user_id
             WHERE t.user_id = :u AND t.purpose = :p"""), {"u": str(user.id), "p": VERIFY})).one()
        if last_minute:
            raise ApiError(429, "RATE_LIMITED", "Vui lòng chờ 60 giây trước khi gửi lại", {"retry_after_s": 60})
        if resends_today >= 5:
            raise ApiError(429, "RATE_LIMITED", "Đã gửi lại quá 5 lần trong 24 giờ")
        await issue_token(db, user, VERIFY)
    return {"status": "ACCEPTED"}


# ------------------------------------------------------------------ UC03 login / refresh / logout
def _client_ip(request: Request) -> str:
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "unknown")


@router.post("/login", response_model=LoginView)
async def login(body: LoginBody, request: Request, response: Response, db: AsyncSession = Depends(get_db)) -> dict:
    settings = get_settings()
    email = body.email.strip().lower()
    email_h, ip_h = keyed_hash(email), keyed_hash(_client_ip(request))
    async with db.begin():
        failures = (await db.execute(text("""
            SELECT count(*) FROM login_attempts
             WHERE email_hash = :e AND ip_hash = :i AND NOT succeeded
               AND attempted_at > now() - make_interval(mins => :w)"""),
            {"e": email_h, "i": ip_h, "w": settings.login_window_minutes})).scalar_one()
        row = (await db.execute(text(f"SELECT {USER_COLUMNS} FROM users WHERE email = :e"), {"e": email})).first()
    if failures >= settings.login_max_failures:
        raise ApiError(429, "RATE_LIMITED", "Đăng nhập sai quá nhiều lần, vui lòng thử lại sau 15 phút")
    user = UserRow(*row) if row else None
    ok = await _verify(body.password, user.password_hash if user else DUMMY_HASH)
    async with db.begin():
        await db.execute(text("INSERT INTO login_attempts (email_hash, ip_hash, succeeded) VALUES (:e, :i, :s)"),
                         {"e": email_h, "i": ip_h, "s": bool(ok and user)})
    if not (ok and user):
        raise ApiError(401, "INVALID_CREDENTIALS", "Email hoặc mật khẩu không đúng")
    if not user.is_active:
        raise ApiError(403, "ACCOUNT_LOCKED", "Tài khoản đã bị khóa")
    async with db.begin():
        # The password was checked outside any lock (bcrypt is slow). Re-check under the users lock that it is still the
        # same hash: a reset/change that committed meanwhile must not leave a valid session made from the old password.
        current = await load_user(db, user.id, lock=True)
        if current is None or current.password_hash != user.password_hash:
            raise ApiError(401, "INVALID_CREDENTIALS", "Email hoặc mật khẩu không đúng")
        if not current.is_active:
            raise ApiError(403, "ACCOUNT_LOCKED", "Tài khoản đã bị khóa")
        raw = await _new_session(db, user.id)
        user = current
    _set_refresh_cookie(response, raw)
    access, expires_in = create_access_token(user)
    return {"access_token": access, "token_type": "bearer", "expires_in": expires_in, "user": user.view()}


@router.post("/refresh", response_model=AccessView)
async def refresh(response: Response, refresh_token: str | None = Cookie(default=None),
                  x_requested_with: str | None = Header(default=None), db: AsyncSession = Depends(get_db)) -> dict:
    if not x_requested_with:          # a cross-site form cannot set custom headers (CSRF defence beside SameSite=Strict)
        raise ApiError(403, "CSRF_REJECTED", "Thiếu header X-Requested-With")
    if not refresh_token:
        raise ApiError(401, "SESSION_REVOKED", "Phiên đăng nhập không hợp lệ")
    async with db.begin():
        found = (await db.execute(text("SELECT id, user_id FROM refresh_sessions WHERE token_hash = :h"),
                                  {"h": sha256_hex(refresh_token)})).first()
        if found is None:
            raise ApiError(401, "SESSION_REVOKED", "Phiên đăng nhập không hợp lệ")
        session_id, user_id = found
        user = await load_user(db, user_id, lock=True)                       # 1. users
        revoked_at, expired, stale = (await db.execute(text("""
            SELECT s.revoked_at, s.expires_at <= now(), s.created_at <= u.password_changed_at
              FROM refresh_sessions s JOIN users u ON u.id = s.user_id
             WHERE s.id = :id FOR UPDATE OF s"""), {"id": str(session_id)})).one()   # 2. refresh_sessions
        if revoked_at is not None or stale:
            raise ApiError(401, "SESSION_REVOKED", "Phiên đăng nhập đã bị thu hồi, vui lòng đăng nhập lại")
        if expired:
            raise ApiError(401, "SESSION_EXPIRED", "Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại")
        if not user.is_active:
            raise ApiError(403, "ACCOUNT_LOCKED", "Tài khoản đã bị khóa")
        await db.execute(text("""UPDATE refresh_sessions SET revoked_at = clock_timestamp(), revoke_reason = 'ROTATED'
                                  WHERE id = :id"""), {"id": str(session_id)})
        raw = await _new_session(db, user.id, previous_id=session_id)
    _set_refresh_cookie(response, raw)
    access, expires_in = create_access_token(user)
    return {"access_token": access, "token_type": "bearer", "expires_in": expires_in}


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(refresh_token: str | None = Cookie(default=None), current: UserRow = Depends(get_current_user),
                 db: AsyncSession = Depends(get_db)) -> Response:
    if refresh_token:
        async with db.begin():
            await load_user(db, current.id, lock=True)
            await db.execute(text("""UPDATE refresh_sessions SET revoked_at = clock_timestamp(), revoke_reason = 'LOGOUT'
                                      WHERE token_hash = :h AND user_id = :u AND revoked_at IS NULL"""),
                             {"h": sha256_hex(refresh_token), "u": str(current.id)})
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_refresh_cookie(response)
    return response


# ------------------------------------------------------------------ UC04 forgot / reset
@router.post("/password/forgot", status_code=status.HTTP_202_ACCEPTED)
async def forgot_password(body: ForgotBody, db: AsyncSession = Depends(get_db)) -> dict:
    """Same answer whatever happens (BR-AUTH-08, AC-AUTH-02): unknown e-mail, locked account and rate limit are silent."""
    email = body.email.strip().lower()
    async with db.begin():
        row = (await db.execute(text("SELECT id FROM users WHERE email = :e"), {"e": email})).first()
        if row is not None:
            user = await load_user(db, row[0], lock=True)
            recent = (await db.execute(text("""SELECT count(*) FROM account_tokens WHERE user_id = :u AND purpose = :p
                                                 AND created_at > now() - interval '1 hour'"""),
                                       {"u": str(user.id), "p": RESET})).scalar_one()
            # UC04 actor is the Customer only; an admin account gets the same answer and no token (Admin: UC05)
            if user.is_active and user.role == "customer" and recent < 3:
                await issue_token(db, user, RESET)
    return {"status": "ACCEPTED", "message": "Nếu email đã đăng ký, chúng tôi đã gửi hướng dẫn đặt lại mật khẩu"}


@router.post("/password/reset", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(body: ResetBody, db: AsyncSession = Depends(get_db)) -> Response:
    _weak_password(body.new_password)
    new_hash = await _hash(body.new_password)               # before any lock
    async with db.begin():
        found = await find_token(db, body.token, RESET)
        if found is None:
            raise ApiError(400, "TOKEN_INVALID", "Liên kết đặt lại mật khẩu không hợp lệ")
        token_id, user_id = found
        owner = await load_user(db, user_id, lock=True)                       # 1. users
        used_at, superseded_at, expired = await lock_token(db, token_id)      # 2. account_tokens
        if used_at is not None or superseded_at is not None or owner.role != "customer":
            raise ApiError(400, "TOKEN_INVALID", "Liên kết đặt lại mật khẩu đã được dùng hoặc đã được thay thế")
        if expired:
            raise ApiError(400, "TOKEN_EXPIRED", "Liên kết đặt lại mật khẩu đã hết hạn")
        await db.execute(text("UPDATE account_tokens SET used_at = clock_timestamp() WHERE id = :id"), {"id": str(token_id)})
        await db.execute(text("""UPDATE users SET password_hash = :p, password_changed_at = clock_timestamp(),
                                         updated_at = clock_timestamp() WHERE id = :u"""), {"p": new_hash, "u": str(user_id)})
        await _revoke_all(db, user_id, "PASSWORD_RESET")                     # 3. refresh_sessions (BR-AUTH-09)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ UC05 change password (SHOULD)
@router.post("/password/change", response_model=AccessView)
async def change_password(body: ChangePasswordBody, response: Response, current: UserRow = Depends(get_current_user),
                          db: AsyncSession = Depends(get_db)) -> dict:
    if not await _verify(body.current_password, current.password_hash):
        raise ApiError(401, "INVALID_CREDENTIALS", "Mật khẩu hiện tại không đúng")
    _weak_password(body.new_password)
    new_hash = await _hash(body.new_password)
    async with db.begin():
        user = await load_user(db, current.id, lock=True)
        if user.password_hash != current.password_hash:         # changed concurrently since we checked
            raise ApiError(409, "PASSWORD_CHANGED_CONCURRENTLY", "Mật khẩu vừa được thay đổi, vui lòng thử lại")
        await db.execute(text("""UPDATE users SET password_hash = :p, password_changed_at = clock_timestamp(),
                                         updated_at = clock_timestamp() WHERE id = :u"""), {"p": new_hash, "u": str(user.id)})
        await _revoke_all(db, user.id, "PASSWORD_CHANGED")       # BR-AUTH-10: every session, then one new for this device
        raw = await _new_session(db, user.id)
    _set_refresh_cookie(response, raw)
    access, expires_in = create_access_token(user)
    return {"access_token": access, "token_type": "bearer", "expires_in": expires_in}
