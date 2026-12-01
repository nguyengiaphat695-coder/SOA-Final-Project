"""P6-02 Auth & User + Notification — against a RUNNING test stack (never the original volume).

Env:
  GATEWAY_BASE_URL     e.g. http://localhost:18080
  AUTH_INTERNAL_URL    auth-service port published by a TEST override, e.g. http://127.0.0.1:18001
  NOTIFICATION_URL     notification-service port published by a TEST override, e.g. http://127.0.0.1:18006
  MAILPIT_URL          Mailpit API (compose profile "test"), e.g. http://127.0.0.1:18025
  STACK_DB_ADMIN_URL   the TEST stack's postgres superuser, e.g. postgresql://bookstore_admin:<pw>@127.0.0.1:55441/postgres
  TEST_ENV_FILE        the test stack's env file (INTERNAL_SERVICE_TOKEN, SEED_* passwords)
  PROMETHEUS_URL       optional, e.g. http://127.0.0.1:19090
Tests change rows of the TEST stack directly (expire a token, lock an account) to reach states that would otherwise
need hours of waiting. Docker CLI is used to stop/start containers of the test stack (fault tests).
"""
import hashlib
import os
import pathlib
import re
import secrets
import subprocess
import time
import uuid
from http.cookies import SimpleCookie
from urllib.parse import urlsplit, urlunsplit

import httpx
import pytest

psycopg = pytest.importorskip("psycopg")
ROOT = pathlib.Path(__file__).resolve().parents[2]
SEEN_SECRETS: list[str] = []          # raw tokens observed in mails during the session (checked against logs at the end)


def _env_file() -> dict:
    p = os.getenv("TEST_ENV_FILE")
    out = {}
    if p and pathlib.Path(p).exists():
        for line in pathlib.Path(p).read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip()
    return out


ENV = _env_file()


def cfg(key: str, default: str | None = None) -> str:
    v = os.getenv(key) or ENV.get(key) or default
    if v is None:
        pytest.skip(f"{key} chưa đặt")
    return v


def sha256(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def strong_password() -> str:
    return secrets.token_urlsafe(12) + "a1"


def phone() -> str:
    return f"09{secrets.randbelow(10**8):08d}"


def docker(*args: str, check: bool = True) -> str:
    r = subprocess.run(["docker", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise RuntimeError(f"docker {' '.join(args)}: {r.stderr}")
    return r.stdout + r.stderr


def wait_until(fn, timeout: float = 30.0, interval: float = 0.3, what: str = "condition"):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = fn()
        if last:
            return last
        time.sleep(interval)
    raise AssertionError(f"timeout waiting for {what} (last={last!r})")


# ------------------------------------------------------------------ clients
@pytest.fixture(scope="session")
def gw():
    with httpx.Client(base_url=cfg("GATEWAY_BASE_URL").rstrip("/"), timeout=20) as c:
        assert c.get("/gateway/health").status_code == 200
        yield c


@pytest.fixture(scope="session")
def internal_token():
    return cfg("INTERNAL_SERVICE_TOKEN")


@pytest.fixture(scope="session")
def auth_internal():
    with httpx.Client(base_url=cfg("AUTH_INTERNAL_URL").rstrip("/"), timeout=10) as c:
        yield c


@pytest.fixture(scope="session")
def ntf():
    with httpx.Client(base_url=cfg("NOTIFICATION_URL").rstrip("/"), timeout=10) as c:
        yield c


class Mailpit:
    def __init__(self, base: str):
        self.c = httpx.Client(base_url=base.rstrip("/"), timeout=10)

    def messages(self, to: str) -> list[dict]:
        return self.c.get("/api/v1/search", params={"query": f'to:"{to}"', "limit": 50}).json().get("messages", [])

    def _messages_or_none(self, to: str) -> list[dict] | None:
        # P6-04: a test that has just restarted the Mailpit container polls during its start-up window, where the
        # published port accepts and drops connections; that is "not ready yet", not a result. Same deadline as before.
        try:
            return self.messages(to)
        except httpx.TransportError:
            return None

    def wait(self, to: str, count: int = 1, timeout: float = 30) -> list[dict]:
        return wait_until(lambda: (m := self._messages_or_none(to)) and len(m) >= count and m, timeout, 0.5, f"{count} mail(s) to {to}")

    def message(self, mid: str) -> dict:
        return self.c.get(f"/api/v1/message/{mid}").json()

    def token_from(self, mid: str) -> tuple[str, str]:
        text = self.message(mid)["Text"]
        m = re.search(r"(https?://\S+?/(verify-email|reset-password)\.html)#token=([A-Za-z0-9_-]+)", text)
        assert m, "mail without a token link"
        SEEN_SECRETS.append(m.group(3))
        return m.group(1), m.group(3)


@pytest.fixture(scope="session")
def mailpit():
    mp = Mailpit(cfg("MAILPIT_URL"))
    try:
        mp.c.get("/api/v1/info").raise_for_status()
    except httpx.HTTPError:
        pytest.skip("Mailpit không chạy (docker compose --profile test)")
    return mp


# ------------------------------------------------------------------ databases of the TEST stack
def _db(dbname: str) -> str:
    p = urlsplit(cfg("STACK_DB_ADMIN_URL").replace("postgresql+psycopg://", "postgresql://"))
    return urlunsplit((p.scheme, p.netloc, "/" + dbname, p.query, p.fragment))


class DB:
    def __init__(self, url: str):
        self.url = url

    def all(self, sql: str, params=None):
        with psycopg.connect(self.url, autocommit=True) as c:
            return c.execute(sql, params or {}).fetchall()

    def one(self, sql: str, params=None):
        rows = self.all(sql, params)
        return rows[0] if rows else None

    def run(self, sql: str, params=None) -> int:
        with psycopg.connect(self.url, autocommit=True) as c:
            return c.execute(sql, params or {}).rowcount


@pytest.fixture(scope="session")
def auth_db():
    return DB(_db(cfg("AUTH_DB_NAME", "auth_db")))


@pytest.fixture(scope="session")
def ntf_db():
    return DB(_db(cfg("NOTIFICATION_DB_NAME", "notification_db")))


# ------------------------------------------------------------------ helpers
def refresh_cookie(resp: httpx.Response) -> str | None:
    for header in resp.headers.get_list("set-cookie"):
        c = SimpleCookie()
        c.load(header)
        if "refresh_token" in c and c["refresh_token"].value:
            return c["refresh_token"].value
    return None


class Account:
    def __init__(self, gw, email, password, user_id):
        self.gw, self.email, self.password, self.user_id = gw, email, password, user_id

    def login(self):
        r = self.gw.post("/api/v1/auth/login", json={"email": self.email, "password": self.password})
        assert r.status_code == 200, r.text
        return r.json()["access_token"], refresh_cookie(r)

    def headers(self):
        return {"Authorization": f"Bearer {self.login()[0]}"}


def refresh(gw, cookie: str, xrw: bool = True) -> httpx.Response:
    headers = {"Cookie": f"refresh_token={cookie}"}
    if xrw:
        headers["X-Requested-With"] = "XMLHttpRequest"
    return gw.post("/api/v1/auth/refresh", headers=headers)


@pytest.fixture
def register(gw):
    def _register(prefix: str = "p602") -> Account:
        email = f"{prefix}_{uuid.uuid4().hex[:10]}@test.bookstore3p.vn"
        password = strong_password()
        r = gw.post("/api/v1/auth/register", json={"full_name": "Khách P6-02", "email": email, "phone": phone(), "password": password})
        assert r.status_code == 201, r.text
        return Account(gw, email, password, r.json()["user_id"])
    return _register


def wait_outbox_idle(auth_db, user_id=None, timeout=60):
    q = "SELECT count(*) FROM outbox_events WHERE status = 'PENDING'" + (" AND aggregate_id = %(u)s" if user_id else "")
    wait_until(lambda: auth_db.one(q, {"u": user_id})[0] == 0, timeout, 0.5, "auth outbox drained")


def insert_token(auth_db, user_id, purpose: str, minutes: int = 30) -> str:
    """A token with a known raw value (concurrency tests), superseding the active one like Auth does."""
    raw = secrets.token_urlsafe(32)
    auth_db.run("UPDATE account_tokens SET superseded_at = now() WHERE user_id = %(u)s AND purpose = %(p)s "
                "AND used_at IS NULL AND superseded_at IS NULL", {"u": user_id, "p": purpose})
    auth_db.run("INSERT INTO account_tokens (user_id, purpose, token_hash, expires_at) VALUES (%(u)s, %(p)s, %(h)s, now() + make_interval(mins => %(m)s))",
                {"u": user_id, "p": purpose, "h": sha256(raw), "m": minutes})
    return raw
