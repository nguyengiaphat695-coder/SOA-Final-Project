"""Fixtures for outbox tests on a DISPOSABLE PostgreSQL 16 server (TARGET_DB_ADMIN_URL, role may CREATE DATABASE).

Each test gets fresh databases: an outbox database with the target `outbox_events` table (taken verbatim from
infra/db/target/order_db.sql) and a receiver database for the sample receiving service. Nothing is dropped.
"""
import asyncio
import os
import pathlib
import re
import socket
import subprocess
import sys
import time
import uuid
from urllib.parse import urlsplit, urlunsplit

import pytest

psycopg = pytest.importorskip("psycopg")
ROOT = pathlib.Path(__file__).resolve().parents[2]
SHARED = ROOT / "shared"
sys.path.insert(0, str(SHARED))
TOKEN = "outbox-test-internal-token-not-real"

RECEIVER_DDL = """
CREATE TABLE applied (aggregate_id uuid PRIMARY KEY, applied_seq int NOT NULL);
CREATE TABLE effects (apply_no bigserial PRIMARY KEY, event_id uuid NOT NULL UNIQUE, aggregate_id uuid NOT NULL, seq int NOT NULL,
                      applied_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE deliveries (id bigserial PRIMARY KEY, event_id uuid NOT NULL, aggregate_id uuid NOT NULL, seq int NOT NULL,
                         request_id text, caller text, outcome text, received_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE nk_effects (event_key text PRIMARY KEY, dest text NOT NULL, aggregate_id uuid NOT NULL, status text NOT NULL, seq int NOT NULL,
                         applied_at timestamptz NOT NULL DEFAULT clock_timestamp());
CREATE TABLE nk_state (dest text NOT NULL, aggregate_id uuid NOT NULL, status text NOT NULL, rank int NOT NULL, PRIMARY KEY (dest, aggregate_id));
"""


def outbox_ddl() -> str:
    sql = (ROOT / "infra/db/target/order_db.sql").read_text(encoding="utf-8")
    table = re.search(r"CREATE TABLE outbox_events \(.*?\n\);", sql, re.S).group(0)
    idx = re.findall(r"^CREATE (?:UNIQUE )?INDEX \w+ ON outbox_events .*?;$", sql, re.M)
    return "\n".join([table, *idx])


def with_db(url: str, name: str, driver: str = "postgresql") -> str:
    p = urlsplit(url.replace("postgresql+psycopg://", "postgresql://"))
    return urlunsplit((driver, p.netloc, "/" + name, p.query, p.fragment))


@pytest.fixture(scope="session")
def admin_url():
    url = os.getenv("TARGET_DB_ADMIN_URL")
    if not url:
        pytest.skip("TARGET_DB_ADMIN_URL chưa đặt: cần PostgreSQL 16 tạm")
    return url.replace("postgresql+psycopg://", "postgresql://")


@pytest.fixture
def dbs(admin_url):
    run = uuid.uuid4().hex[:10]
    names = {"outbox": f"obx_{run}", "receiver": f"rcv_{run}"}
    with psycopg.connect(admin_url, autocommit=True) as c:
        for n in names.values():
            c.execute(f'CREATE DATABASE "{n}"')
    with psycopg.connect(with_db(admin_url, names["outbox"]), autocommit=True) as c:
        c.execute(outbox_ddl())
    with psycopg.connect(with_db(admin_url, names["receiver"]), autocommit=True) as c:
        c.execute(RECEIVER_DDL)
    return {k: {"sync": with_db(admin_url, n), "async": with_db(admin_url, n, "postgresql+asyncpg")} for k, n in names.items()}


def q(url, sql, params=None):
    with psycopg.connect(url) as c:
        return c.execute(sql, params).fetchall()


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def subprocess_env(extra: dict) -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(SHARED), str(ROOT)])
    env["INTERNAL_SERVICE_TOKEN"] = TOKEN
    env.update({k: str(v) for k, v in extra.items()})
    return env


@pytest.fixture
def receiver(dbs):
    port = free_port()
    import tempfile
    log = open(pathlib.Path(tempfile.gettempdir()) / f"bs3p_receiver_{port}.log", "w", encoding="utf-8")
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "tests.outbox.receiver_app:app", "--host", "127.0.0.1", "--port", str(port),
                             "--log-level", "warning"], cwd=ROOT, env=subprocess_env({"RECEIVER_DB_URL": dbs["receiver"]["async"]}),
                            stdout=log, stderr=subprocess.STDOUT)
    url = f"http://127.0.0.1:{port}"
    import httpx
    for _ in range(100):
        try:
            if httpx.get(url + "/health", timeout=0.5).status_code == 200:
                break
        except Exception:
            time.sleep(0.1)
    else:
        proc.kill()
        raise RuntimeError("receiver did not start")
    yield url
    proc.terminate()
    proc.wait(10)
    log.close()                       # log stays in the temp dir (Windows may still hold the handle briefly)


def start_worker(dbs, receiver_url, name, **cfg):
    """Worker output goes to temp FILES, not pipes: an undrained pipe would block the worker on its own log writes
    (a frozen process) and distort lease measurements."""
    import tempfile
    env = subprocess_env({"OUTBOX_DB_URL": dbs["outbox"]["async"], "RECEIVER_URL": receiver_url, "WORKER_NAME": name, **cfg})
    out = tempfile.NamedTemporaryFile("w+", suffix=f"_{name}.out", delete=False, encoding="utf-8")
    err = tempfile.NamedTemporaryFile("w+", suffix=f"_{name}.err", delete=False, encoding="utf-8")
    proc = subprocess.Popen([sys.executable, str(ROOT / "tests" / "outbox" / "worker_proc.py")], cwd=ROOT, env=env,
                            stdout=out, stderr=err, text=True)
    proc._files = (out, err)
    return proc


def finish(proc, timeout=180):
    import json
    proc.wait(timeout=timeout)
    texts = []
    for f in proc._files:
        f.flush()
        f.seek(0)
        texts.append(f.read())
        f.close()
    line = next((l for l in reversed(texts[0].strip().splitlines()) if l.startswith("{")), "{}")
    return proc.returncode, json.loads(line), texts[1]


def append_events(dbs, events, request_id_prefix="req", destination="test-receiver", event_type="TEST_EVENT", sequential=False):
    """events: list of (aggregate_id, payload). Appended concurrently (8 tasks, or one by one) through append_event()."""
    from sqlalchemy.ext.asyncio import create_async_engine
    from bookstore_shared.outbox import append_event
    from bookstore_shared.request_context import reset_request_id, set_request_id

    async def go():
        engine = create_async_engine(dbs["outbox"]["async"], pool_size=8)
        sem = asyncio.Semaphore(1 if sequential else 8)

        async def one(i, agg, payload):
            async with sem:
                tok = set_request_id(f"{request_id_prefix}-{i:06d}")
                try:
                    async with engine.begin() as conn:
                        await append_event(conn, aggregate_type="TEST", aggregate_id=agg, event_type=payload.pop("_event_type", event_type),
                                           destination=payload.pop("_destination", destination), payload={"aggregate": str(agg), **payload})
                finally:
                    reset_request_id(tok)
        await asyncio.gather(*(one(i, a, p) for i, (a, p) in enumerate(events)))
        await engine.dispose()
    asyncio.run(go())
