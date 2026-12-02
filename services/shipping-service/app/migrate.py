"""Bring shipping_db to the Alembic head before the service starts (Dockerfile CMD).

    python -m app.migrate

- New, empty database: upgrade 0001 -> head.
- Database already under Alembic: upgrade to head (no-op if current).
- Baseline database created by the old create_all (tables present, no alembic_version): REFUSED. The operator must
  first back it up and prove/stamp it with infra/db/verify_and_stamp.py (infra/db/README.md). The service never
  stamps or rewrites a legacy database on its own.
"""
import os
import pathlib
import sys

import psycopg
from alembic.config import main as alembic_main

ROOT = pathlib.Path(__file__).resolve().parents[1]


def plain_url(url: str) -> str:
    for prefix in ("postgresql+asyncpg://", "postgresql+psycopg://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql://" + url[len(prefix):]
    return url


def main() -> int:
    url = os.environ.get("MIGRATION_DATABASE_URL") or os.environ["DATABASE_URL"]
    expected = os.environ.setdefault("MIGRATION_EXPECTED_DB", "shipping_db")
    with psycopg.connect(plain_url(url), connect_timeout=10) as conn:
        if conn.execute("SELECT current_database()").fetchone()[0] != expected:
            print("shipping-service migrate: REFUSED - unexpected database", file=sys.stderr)
            return 3
        tables = {r[0] for r in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'").fetchall()}
    if tables and "alembic_version" not in tables:
        print("shipping-service migrate: REFUSED - database has tables but no alembic_version (baseline create_all). "
              "Back it up and run infra/db/verify_and_stamp.py first.", file=sys.stderr)
        return 3
    os.environ["MIGRATION_DATABASE_URL"] = url
    alembic_main(argv=["-c", str(ROOT / "alembic.ini"), "upgrade", "head"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
