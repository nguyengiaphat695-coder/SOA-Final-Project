"""UC01–UC05 through the Gateway: register, verify, resend, login/refresh/logout, forgot/reset, change password."""
import os
import base64
import json
import threading
import time
import uuid

import pytest
from psycopg import sql

from .conftest import (insert_token, refresh, refresh_cookie, sha256, strong_password, wait_outbox_idle,
                       wait_until)


def time_travel(auth_db, user_id, minutes: int) -> None:
    """Move the account and its tokens back in time together (as if `minutes` had passed)."""
    auth_db.run("UPDATE users SET created_at = created_at - make_interval(mins => %(m)s) WHERE id = %(u)s", {"u": user_id, "m": minutes})
    auth_db.run("UPDATE account_tokens SET created_at = created_at - make_interval(mins => %(m)s) WHERE user_id = %(u)s",
                {"u": user_id, "m": minutes})


def jwt_payload(token: str) -> dict:
    part = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


# ------------------------------------------------------------------ UC01 / UC02
def test_register_unverified_hash_only_and_outbox_event(gw, register, auth_db):
    """AC-AUTH-06: 201, account unverified, password and token stored as hashes, mail event in the outbox."""
    acc = register()
    row = auth_db.one("SELECT email_verified_at, password_hash, role FROM users WHERE id = %(u)s", {"u": acc.user_id})
    assert row[0] is None and row[1].startswith("$2b$") and acc.password not in row[1] and row[2] == "customer"
    tok = auth_db.one("SELECT token_hash, expires_at - created_at FROM account_tokens WHERE user_id = %(u)s AND purpose = 'EMAIL_VERIFICATION'",
                      {"u": acc.user_id})
    assert len(tok[0]) == 64 and tok[1].total_seconds() == 24 * 3600                         # BR-AUTH-03: hash only, 24 h
    ev = auth_db.one("SELECT event_type, destination, payload->>'event_key' FROM outbox_events WHERE aggregate_id = %(u)s ORDER BY aggregate_seq",
                     {"u": acc.user_id})
    assert ev[0] == "NOTIFICATION_REQUEST" and ev[1] == "notification" and ev[2].startswith("EMAIL_VERIFICATION:")
    dup = gw.post("/api/v1/auth/register", json={"full_name": "Khách P6-02", "email": acc.email.upper(), "phone": "0912345678",
                                                  "password": acc.password})
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "EMAIL_EXISTS"          # e-mail stored lower-case, unique


def test_register_rejects_weak_password_and_bad_phone(gw):
    base = {"full_name": "Khách", "email": "weak_x@test.bookstore3p.vn"}
    assert gw.post("/api/v1/auth/register", json={**base, "phone": "0912345678", "password": "onlyletters"}).status_code == 422
    assert gw.post("/api/v1/auth/register", json={**base, "phone": "0912345678", "password": "12345678"}).status_code == 422
    assert gw.post("/api/v1/auth/register", json={**base, "phone": "091234567", "password": "abc12345"}).status_code == 422


def test_e2e_register_outbox_notification_mailpit_verify(gw, register, mailpit, auth_db, ntf_db):
    """Register -> outbox -> Notification -> Mailpit -> verify through the Gateway (+ AC-AUTH-01 second use)."""
    acc = register()
    msgs = mailpit.wait(acc.email)
    assert len(msgs) == 1
    page, token = mailpit.token_from(msgs[0]["ID"])
    assert page.endswith("/verify-email.html")                                                # token only in the fragment
    me = gw.get("/api/v1/users/me", headers=acc.headers()).json()
    assert me["email_verified"] is False
    r = gw.post("/api/v1/auth/verify-email", json={"token": token})
    assert r.status_code == 200 and r.json() == {"email_verified": True, "already_verified": False}
    again = gw.post("/api/v1/auth/verify-email", json={"token": token})
    assert again.status_code == 200 and again.json()["already_verified"] is True              # AC-AUTH-01
    assert gw.get("/api/v1/users/me", headers=acc.headers()).json()["email_verified"] is True
    assert jwt_payload(acc.login()[0])["email_verified"] is True
    wait_outbox_idle(auth_db, acc.user_id)
    ev = auth_db.one("SELECT status, payload ? 'secret_link' FROM outbox_events WHERE aggregate_id = %(u)s", {"u": acc.user_id})
    assert ev == ("DISPATCHED", False)                                                        # BR-OBX-07
    n = ntf_db.one("SELECT status, secret_link, message_id, attempt_count FROM notifications WHERE recipient_email = %(e)s", {"e": acc.email})
    assert n[0] == "SENT" and n[1] is None and n[2] == "<" + mailpit.message(msgs[0]["ID"])["MessageID"] + ">" and n[3] == 1


def test_verify_token_expired_invalid(gw, register, auth_db):
    acc = register()
    raw = insert_token(auth_db, acc.user_id, "EMAIL_VERIFICATION", minutes=10)
    auth_db.run("UPDATE account_tokens SET created_at = now() - interval '2 days', expires_at = now() - interval '1 day' "
                "WHERE token_hash = %(h)s", {"h": sha256(raw)})
    r = gw.post("/api/v1/auth/verify-email", json={"token": raw})
    assert r.status_code == 400 and r.json()["error"]["code"] == "TOKEN_EXPIRED"
    r = gw.post("/api/v1/auth/verify-email", json={"token": "x" * 43})
    assert r.status_code == 400 and r.json()["error"]["code"] == "TOKEN_INVALID"
    assert auth_db.one("SELECT email_verified_at FROM users WHERE id = %(u)s", {"u": acc.user_id})[0] is None


def test_resend_supersedes_old_token_and_cancels_old_mail(gw, register, mailpit, auth_db, ntf_db):
    """AC-NTF-04/07: the old mail is still PENDING (SMTP down) when the customer resends: old mail CANCELLED and never
    sent, old token unusable, one transaction: supersede -> cancel event -> new token -> new mail event."""
    from .conftest import docker
    docker("stop", f"{os.getenv('TEST_STACK_PREFIX', 'bookstore')}-mailpit")
    try:
        acc = register("resend")
        old = wait_until(lambda: ntf_db.one("SELECT id, status, attempt_count FROM notifications WHERE recipient_email = %(e)s",
                                            {"e": acc.email}), 30, 0.3, "old mail stored")
        wait_until(lambda: ntf_db.one("SELECT attempt_count >= 1 AND status = 'PENDING' FROM notifications WHERE id = %(i)s",
                                      {"i": old[0]})[0], 30, 0.3, "old mail failed temporarily")
        old_hash = auth_db.one("SELECT token_hash FROM account_tokens WHERE user_id = %(u)s", {"u": acc.user_id})[0]
        headers = acc.headers()
        r = gw.post("/api/v1/auth/verify-email/resend", headers=headers)
        assert r.status_code == 429 and r.json()["error"]["code"] == "RATE_LIMITED"            # 1 per 60 s
        time_travel(auth_db, acc.user_id, 2)
        r = gw.post("/api/v1/auth/verify-email/resend", headers=headers)
        assert r.status_code == 202
        # The worker updates row versions after commit, so xmin can change. The timestamps are a consistency check.
        # The rollback test below exercises atomicity directly.
        toks = auth_db.all("SELECT token_hash, superseded_at IS NOT NULL, created_at FROM account_tokens WHERE user_id = %(u)s ORDER BY created_at",
                           {"u": acc.user_id})
        assert [t[1] for t in toks] == [True, False] and toks[0][0] == old_hash
        evs = auth_db.all("SELECT event_type, payload->>'event_key', created_at FROM outbox_events WHERE aggregate_id = %(u)s ORDER BY aggregate_seq",
                          {"u": acc.user_id})
        assert [e[0] for e in evs] == ["NOTIFICATION_REQUEST", "NOTIFICATION_CANCEL", "NOTIFICATION_REQUEST"]
        assert evs[1][1] == evs[0][1]                                                          # cancel targets the old mail
        assert evs[1][2] == evs[2][2] == toks[1][2]                                            # consistent transaction timestamps
        assert evs[0][2] != evs[1][2]                                                          # the first mail was another transaction
        wait_until(lambda: ntf_db.one("SELECT status, secret_link IS NULL FROM notifications WHERE id = %(i)s", {"i": old[0]}) == ("CANCELLED", True),
                   30, 0.3, "old mail cancelled")
    finally:
        docker("start", f"{os.getenv('TEST_STACK_PREFIX', 'bookstore')}-mailpit")
    msgs = mailpit.wait(acc.email, 1, 60)
    time.sleep(3)
    msgs = mailpit.messages(acc.email)
    assert len(msgs) == 1                                                                       # only the new mail is sent
    _, new_token = mailpit.token_from(msgs[0]["ID"])
    assert sha256(new_token) == toks[1][0]
    assert gw.post("/api/v1/auth/verify-email", json={"token": new_token}).status_code == 200
    r = gw.post("/api/v1/auth/verify-email/resend", headers=acc.headers())
    assert r.status_code == 409 and r.json()["error"]["code"] == "ALREADY_VERIFIED"


def test_resend_rolls_back_supersede_token_and_outbox_on_final_insert_error(gw, register, auth_db):
    acc = register("resend_rollback")
    headers = acc.headers()
    time_travel(auth_db, acc.user_id, 2)
    params = {"u": acc.user_id}
    tokens_sql = "SELECT id, used_at, superseded_at FROM account_tokens WHERE user_id = %(u)s ORDER BY created_at"
    events_sql = "SELECT event_id, event_type, payload->>'event_key' FROM outbox_events WHERE aggregate_id = %(u)s ORDER BY aggregate_seq"
    tokens = auth_db.all(tokens_sql, params)
    events = auth_db.all(events_sql, params)
    assert len(tokens) == len(events) == 1 and tokens[0][1:] == (None, None)

    fault = sql.Identifier(f"fail_resend_{uuid.uuid4().hex}")
    auth_db.run(sql.SQL("""
        CREATE FUNCTION {}() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'test: reject replacement mail';
        END;
        $$
    """).format(fault))
    try:
        auth_db.run(sql.SQL("""
            CREATE TRIGGER {} BEFORE INSERT ON outbox_events FOR EACH ROW
            WHEN (NEW.aggregate_type = 'USER' AND NEW.aggregate_id = {} AND NEW.event_type = 'NOTIFICATION_REQUEST')
            EXECUTE FUNCTION {}()
        """).format(fault, sql.Literal(acc.user_id), fault))
        try:
            failed = gw.post("/api/v1/auth/verify-email/resend", headers=headers)
        finally:
            auth_db.run(sql.SQL("DROP TRIGGER {} ON outbox_events").format(fault))

        assert failed.status_code == 503 and failed.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
        assert auth_db.all(tokens_sql, params) == tokens
        assert auth_db.all(events_sql, params) == events
    finally:
        auth_db.run(sql.SQL("DROP FUNCTION {}()").format(fault))

    assert gw.post("/api/v1/auth/verify-email/resend", headers=headers).status_code == 202
    old, new = auth_db.all(tokens_sql, params)
    assert old[0] == tokens[0][0] and old[2] is not None and new[1:] == (None, None)
    assert [event[1:] for event in auth_db.all(events_sql, params)] == [
        events[0][1:], ("NOTIFICATION_CANCEL", events[0][2]), ("NOTIFICATION_REQUEST", f"EMAIL_VERIFICATION:{new[0]}")
    ]


def test_superseded_token_is_unusable(gw, register, auth_db):
    acc = register()
    first = insert_token(auth_db, acc.user_id, "EMAIL_VERIFICATION")
    second = insert_token(auth_db, acc.user_id, "EMAIL_VERIFICATION")
    r = gw.post("/api/v1/auth/verify-email", json={"token": first})
    assert r.status_code == 400 and r.json()["error"]["code"] == "TOKEN_SUPERSEDED"
    assert gw.post("/api/v1/auth/verify-email", json={"token": second}).status_code == 200


def test_resend_daily_limit(gw, register, auth_db):
    acc = register()
    headers = acc.headers()
    for _ in range(5):
        time_travel(auth_db, acc.user_id, 2)
        assert gw.post("/api/v1/auth/verify-email/resend", headers=headers).status_code == 202
    time_travel(auth_db, acc.user_id, 2)
    r = gw.post("/api/v1/auth/verify-email/resend", headers=headers)
    assert r.status_code == 429                                                                # 5 per day (registration excluded)


# ------------------------------------------------------------------ UC03
def test_login_jwt_claims_and_cookie_attributes(gw, register):
    acc = register()
    r = gw.post("/api/v1/auth/login", json={"email": acc.email, "password": acc.password})
    assert r.status_code == 200 and r.json()["expires_in"] == 900 and r.json()["user"]["email_verified"] is False
    p = jwt_payload(r.json()["access_token"])
    assert {"sub", "role", "email", "email_verified", "name", "iat", "exp", "jti"} <= set(p) and p["exp"] - p["iat"] == 900
    cookie = r.headers["set-cookie"]
    for attr in ("HttpOnly", "Secure", "SameSite=strict", "Path=/api/v1/auth", "Max-Age=604800"):
        assert attr.lower() in cookie.lower(), attr


def test_login_generic_error_and_rate_limit(gw, register):
    """AC-AUTH-07: wrong password -> generic 401; beyond 5 failures in 15 min (e-mail + IP) -> 429."""
    acc = register()
    unknown = gw.post("/api/v1/auth/login", json={"email": "nobody_" + acc.email, "password": "whatever1"})
    codes = [gw.post("/api/v1/auth/login", json={"email": acc.email, "password": "Wrong12345"}) for _ in range(5)]
    assert all(c.status_code == 401 for c in codes)
    assert unknown.status_code == 401 and unknown.json()["error"] == codes[0].json()["error"]
    sixth = gw.post("/api/v1/auth/login", json={"email": acc.email, "password": acc.password})
    assert sixth.status_code == 429


def test_locked_account(gw, register, auth_db):
    acc = register()
    access, cookie = acc.login()
    auth_db.run("UPDATE users SET is_active = false WHERE id = %(u)s", {"u": acc.user_id})
    try:
        r = gw.post("/api/v1/auth/login", json={"email": acc.email, "password": acc.password})
        assert r.status_code == 403 and r.json()["error"]["code"] == "ACCOUNT_LOCKED"
        assert gw.get("/api/v1/users/me", headers={"Authorization": f"Bearer {access}"}).status_code == 403
        assert refresh(gw, cookie).status_code == 403
    finally:
        auth_db.run("UPDATE users SET is_active = true WHERE id = %(u)s", {"u": acc.user_id})


def test_refresh_rotation_reuse_and_csrf_header(gw, register, auth_db):
    acc = register()
    _, c1 = acc.login()
    assert refresh(gw, c1, xrw=False).status_code == 403                                        # X-Requested-With required
    r = refresh(gw, c1)
    assert r.status_code == 200 and r.json()["expires_in"] == 900
    c2 = refresh_cookie(r)
    assert c2 and c2 != c1
    reuse = refresh(gw, c1)
    assert reuse.status_code == 401 and reuse.json()["error"]["code"] == "SESSION_REVOKED"
    rows = auth_db.all("SELECT token_hash, previous_session_id, revoke_reason FROM refresh_sessions WHERE user_id = %(u)s ORDER BY created_at",
                       {"u": acc.user_id})
    assert rows[0][0] == sha256(c1) and rows[0][2] == "ROTATED" and rows[1][0] == sha256(c2) and rows[1][1] is not None
    assert refresh(gw, c2).status_code == 200


def test_two_refreshes_with_the_same_token(gw, register):
    acc = register()
    _, cookie = acc.login()
    results = []
    barrier = threading.Barrier(5)

    def go():
        barrier.wait()
        results.append(refresh(gw, cookie).status_code)
    threads = [threading.Thread(target=go) for _ in range(5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results) == [200, 401, 401, 401, 401], results


def test_logout_revokes_current_session(gw, register):
    acc = register()
    access, cookie = acc.login()
    _, other = acc.login()
    r = gw.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {access}", "Cookie": f"refresh_token={cookie}"})
    assert r.status_code == 204 and "refresh_token=" in r.headers.get("set-cookie", "")
    assert refresh(gw, cookie).status_code == 401
    assert refresh(gw, other).status_code == 200                                               # other devices unaffected
    assert gw.post("/api/v1/auth/logout").status_code == 401


# ------------------------------------------------------------------ UC04
def test_forgot_same_answer_and_no_mail_for_unknown(gw, register, auth_db, mailpit):
    """AC-AUTH-02."""
    acc = register()
    known = gw.post("/api/v1/auth/password/forgot", json={"email": acc.email})
    ghost = "ghost_" + acc.email
    unknown = gw.post("/api/v1/auth/password/forgot", json={"email": ghost})
    assert known.status_code == unknown.status_code == 202 and known.json() == unknown.json()
    assert auth_db.one("SELECT count(*) FROM users WHERE email = %(e)s", {"e": ghost})[0] == 0
    msgs = mailpit.wait(acc.email, 2)                                                           # verification + reset
    assert any("Đặt lại" in m["Subject"] for m in msgs)
    time.sleep(1)
    assert mailpit.messages(ghost) == []


def test_reset_password_revokes_all_sessions(gw, register, mailpit, auth_db):
    """AC-AUTH-03 / BR-AUTH-09: every refresh session revoked; old password refused; old access token still valid
    for at most 15 minutes (documented, services verify JWT themselves)."""
    acc = register()
    access_a, cookie_a = acc.login()
    _, cookie_b = acc.login()
    gw.post("/api/v1/auth/password/forgot", json={"email": acc.email})
    msgs = wait_until(lambda: [m for m in mailpit.messages(acc.email) if "Đặt lại" in m["Subject"]], 30, 0.5, "reset mail")
    page, token = mailpit.token_from(msgs[0]["ID"])
    assert page.endswith("/reset-password.html")
    weak = gw.post("/api/v1/auth/password/reset", json={"token": token, "new_password": "short"})
    assert weak.status_code == 422 and weak.json()["error"]["code"] == "WEAK_PASSWORD"         # token not consumed
    new_password = strong_password()
    r = gw.post("/api/v1/auth/password/reset", json={"token": token, "new_password": new_password})
    assert r.status_code == 204
    assert refresh(gw, cookie_a).status_code == 401 and refresh(gw, cookie_b).status_code == 401
    assert auth_db.one("SELECT count(*) FROM refresh_sessions WHERE user_id = %(u)s AND revoked_at IS NULL", {"u": acc.user_id})[0] == 0
    assert gw.post("/api/v1/auth/login", json={"email": acc.email, "password": acc.password}).status_code == 401
    assert gw.post("/api/v1/auth/login", json={"email": acc.email, "password": new_password}).status_code == 200
    reuse = gw.post("/api/v1/auth/password/reset", json={"token": token, "new_password": strong_password()})
    assert reuse.status_code == 400 and reuse.json()["error"]["code"] == "TOKEN_INVALID"
    assert gw.get("/api/v1/users/me", headers={"Authorization": f"Bearer {access_a}"}).status_code == 200   # <= 15 min, documented


def test_reset_token_expired_and_superseded(gw, register, auth_db):
    acc = register()
    t1 = insert_token(auth_db, acc.user_id, "PASSWORD_RESET")
    t2 = insert_token(auth_db, acc.user_id, "PASSWORD_RESET")
    r = gw.post("/api/v1/auth/password/reset", json={"token": t1, "new_password": strong_password()})
    assert r.status_code == 400 and r.json()["error"]["code"] == "TOKEN_INVALID"                # only the newest is valid
    auth_db.run("UPDATE account_tokens SET created_at = now() - interval '2 hours', expires_at = now() - interval '1 hour' "
                "WHERE token_hash = %(h)s", {"h": sha256(t2)})
    r = gw.post("/api/v1/auth/password/reset", json={"token": t2, "new_password": strong_password()})
    assert r.status_code == 400 and r.json()["error"]["code"] == "TOKEN_EXPIRED"


@pytest.mark.parametrize("round_no", range(8))
def test_refresh_concurrent_with_reset(gw, register, auth_db, round_no):
    """AC-AUTH-09 / BR-AUTH-14: refresh(R) and reset in parallel. Afterwards no refresh session is active, and R and
    every token issued from R are refused."""
    acc = register("race")
    _, cookie = acc.login()
    token = insert_token(auth_db, acc.user_id, "PASSWORD_RESET")
    out = {}
    barrier = threading.Barrier(2)

    def do_refresh():
        barrier.wait()
        out["refresh"] = refresh(gw, cookie)

    def do_reset():
        barrier.wait()
        out["reset"] = gw.post("/api/v1/auth/password/reset", json={"token": token, "new_password": strong_password()})
    threads = [threading.Thread(target=do_refresh), threading.Thread(target=do_reset)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert out["reset"].status_code == 204
    assert out["refresh"].status_code in (200, 401)
    assert auth_db.one("SELECT count(*) FROM refresh_sessions WHERE user_id = %(u)s AND revoked_at IS NULL", {"u": acc.user_id})[0] == 0
    assert refresh(gw, cookie).status_code == 401
    if out["refresh"].status_code == 200:
        assert refresh(gw, refresh_cookie(out["refresh"])).status_code == 401


# ------------------------------------------------------------------ UC05 (SHOULD)
def test_change_password_revokes_other_devices(gw, register):
    """AC-AUTH-04: change on A while logged in on A and B: B refused, A gets a new session and continues."""
    acc = register()
    access_a, cookie_a = acc.login()
    _, cookie_b = acc.login()
    bad = gw.post("/api/v1/auth/password/change", headers={"Authorization": f"Bearer {access_a}"},
                  json={"current_password": "Wrong12345", "new_password": strong_password()})
    assert bad.status_code == 401
    new_password = strong_password()
    r = gw.post("/api/v1/auth/password/change", headers={"Authorization": f"Bearer {access_a}"},
                json={"current_password": acc.password, "new_password": new_password})
    assert r.status_code == 200 and r.json()["access_token"]
    new_cookie = refresh_cookie(r)
    assert refresh(gw, cookie_b).status_code == 401 and refresh(gw, cookie_a).status_code == 401
    assert refresh(gw, new_cookie).status_code == 200



# ------------------------------------------------------------------ P6-02 closure: old password vs reset/change
def _race(fn_a, fn_b, delay_b: float):
    out = {}
    barrier = threading.Barrier(2)

    def a():
        barrier.wait()
        out["a"] = fn_a()

    def b():
        barrier.wait()
        time.sleep(delay_b)
        out["b"] = fn_b()
    ts = [threading.Thread(target=a), threading.Thread(target=b)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    return out["a"], out["b"]


@pytest.mark.parametrize("delay_ms", [0, 20, 40, 60, 80, 120, 160, 200])
def test_login_with_old_password_concurrent_with_reset(gw, register, auth_db, delay_ms):
    """No valid session may come out of the OLD password once the reset has completed (login read the old hash,
    reset committed, then login would insert its session)."""
    acc = register("lr")
    token = insert_token(auth_db, acc.user_id, "PASSWORD_RESET")
    reset, login = _race(lambda: gw.post("/api/v1/auth/password/reset", json={"token": token, "new_password": strong_password()}),
                         lambda: gw.post("/api/v1/auth/login", json={"email": acc.email, "password": acc.password}), delay_ms / 1000)
    assert reset.status_code == 204
    assert login.status_code in (200, 401)
    assert auth_db.one("SELECT count(*) FROM refresh_sessions WHERE user_id = %(u)s AND revoked_at IS NULL", {"u": acc.user_id})[0] == 0
    if login.status_code == 200:
        assert refresh(gw, refresh_cookie(login)).status_code == 401


@pytest.mark.parametrize("delay_ms", [0, 40, 80, 160])
def test_login_with_old_password_concurrent_with_change(gw, register, auth_db, delay_ms):
    acc = register("lc")
    access, _ = acc.login()
    change, login = _race(lambda: gw.post("/api/v1/auth/password/change", headers={"Authorization": f"Bearer {access}"},
                                          json={"current_password": acc.password, "new_password": strong_password()}),
                          lambda: gw.post("/api/v1/auth/login", json={"email": acc.email, "password": acc.password}), delay_ms / 1000)
    assert change.status_code == 200
    assert auth_db.one("SELECT count(*) FROM refresh_sessions WHERE user_id = %(u)s AND revoked_at IS NULL", {"u": acc.user_id})[0] == 1
    assert refresh(gw, refresh_cookie(change)).status_code == 200                 # only the device that changed it
    if login.status_code == 200:
        assert refresh(gw, refresh_cookie(login)).status_code == 401


def test_forgot_password_does_not_apply_to_admin(gw, auth_db):
    """UC04 actor is the Customer only: an admin e-mail gets the same 202 but no token and no mail."""
    before = auth_db.one("""SELECT count(*) FROM account_tokens t JOIN users u ON u.id = t.user_id
                             WHERE u.email = 'admin@bookstore3p.vn' AND t.purpose = 'PASSWORD_RESET'""")[0]
    r = gw.post("/api/v1/auth/password/forgot", json={"email": "admin@bookstore3p.vn"})
    assert r.status_code == 202
    after = auth_db.one("""SELECT count(*) FROM account_tokens t JOIN users u ON u.id = t.user_id
                            WHERE u.email = 'admin@bookstore3p.vn' AND t.purpose = 'PASSWORD_RESET'""")[0]
    assert after == before
