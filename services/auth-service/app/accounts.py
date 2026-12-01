"""One-time account tokens and the e-mail events that go with them (BR-AUTH-03/04/08, BR-NTF-06/15).

issue_token() must run inside the caller's transaction AFTER the caller has locked the users row, and performs the
writes in the order fixed by BR-NTF-06:
    supersede the old token -> outbox NOTIFICATION_CANCEL(old) -> new token -> outbox NOTIFICATION_REQUEST(new)
Outbox delivery is FIFO per user (aggregate USER/<user_id>), so the cancel always reaches Notification before the
new mail. The raw token exists only in the returned link, the outbox payload (removed when the event leaves the
queue, BR-OBX-07) and the PENDING notification.
"""
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.security import UserRow, new_opaque_token, sha256_hex
from bookstore_shared.outbox import append_event

VERIFY = "EMAIL_VERIFICATION"
RESET = "PASSWORD_RESET"
PAGES = {VERIFY: "verify-email.html", RESET: "reset-password.html"}
DESTINATION = "notification"
EV_REQUEST = "NOTIFICATION_REQUEST"
EV_CANCEL = "NOTIFICATION_CANCEL"


def event_key(purpose: str, token_id) -> str:
    return f"{purpose}:{token_id}"


def ttl_seconds(purpose: str) -> int:
    s = get_settings()
    return s.verify_token_hours * 3600 if purpose == VERIFY else s.reset_token_minutes * 60


async def issue_token(db: AsyncSession, user: UserRow, purpose: str) -> None:
    superseded = (await db.execute(text("""
        UPDATE account_tokens SET superseded_at = clock_timestamp()
         WHERE user_id = :u AND purpose = :p AND used_at IS NULL AND superseded_at IS NULL
        RETURNING id, expires_at, expires_at > now() AS live"""), {"u": str(user.id), "p": purpose})).all()
    for old_id, old_expires, live in superseded:
        if live:   # an expired token's mail is never sent anyway (worker + Notification check expiry)
            await append_event(db, aggregate_type="USER", aggregate_id=user.id, event_type=EV_CANCEL, destination=DESTINATION,
                               payload={"event_key": event_key(purpose, old_id), "token_expires_at": old_expires.isoformat()})
    raw = new_opaque_token()
    token_id, expires_at = (await db.execute(text("""
        INSERT INTO account_tokens (user_id, purpose, token_hash, expires_at)
        VALUES (:u, :p, :h, now() + make_interval(secs => :ttl)) RETURNING id, expires_at"""),
        {"u": str(user.id), "p": purpose, "h": sha256_hex(raw), "ttl": ttl_seconds(purpose)})).one()
    link = f"{get_settings().public_base_url.rstrip('/')}/{PAGES[purpose]}#token={raw}"
    await append_event(db, aggregate_type="USER", aggregate_id=user.id, event_type=EV_REQUEST, destination=DESTINATION, payload={
        "event_key": event_key(purpose, token_id),
        "type": purpose,
        "recipient_email": user.email,
        "recipient_name": user.full_name,
        "template_data": {"expires_in_minutes": ttl_seconds(purpose) // 60},
        "secret_link": link,
        "token_expires_at": expires_at.isoformat(),
    })


async def find_token(db: AsyncSession, raw: str, purpose: str):
    """Unlocked lookup (user_id only). Callers then lock users -> account_tokens in that order."""
    return (await db.execute(text("SELECT id, user_id FROM account_tokens WHERE token_hash = :h AND purpose = :p"),
                             {"h": sha256_hex(raw), "p": purpose})).first()


async def lock_token(db: AsyncSession, token_id):
    return (await db.execute(text("""SELECT used_at, superseded_at, expires_at <= now() AS expired
                                        FROM account_tokens WHERE id = :id FOR UPDATE"""), {"id": str(token_id)})).one()
