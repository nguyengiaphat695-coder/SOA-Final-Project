"""Stamp an EXISTING baseline database at 0001_baseline only after proving its schema matches that revision (P6-00).

    python infra/db/verify_and_stamp.py <service> --database-url URL --reference-url URL [--dry-run]

  <service>        e.g. auth-service (uses services/<service>/alembic.ini)
  --database-url   the existing database created by the baseline code (connect as its service role)
  --reference-url  an EMPTY scratch database; this script upgrades it to 0001_baseline and uses it as the reference

Refuses when: the existing database already has an alembic_version table, the reference is not empty,
or the schemas differ (infra/db/schema_fingerprint.py). It never changes tables or data: `alembic stamp` only
creates the alembic_version table with one row.
"""
import argparse
import os
import pathlib
import sys

import psycopg
from alembic.config import main as alembic_main

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from schema_fingerprint import compare, plain_url  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
BASELINE = "0001_baseline"


def alembic(service: str, url: str, *args: str) -> None:
    os.environ["MIGRATION_DATABASE_URL"] = url
    os.environ.pop("MIGRATION_EXPECTED_DB", None)
    alembic_main(argv=["-c", str(ROOT / "services" / service / "alembic.ini"), *args])


def table_names(url: str) -> set:
    with psycopg.connect(plain_url(url)) as conn:
        return {r[0] for r in conn.execute("select tablename from pg_tables where schemaname = 'public'").fetchall()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("service")
    ap.add_argument("--database-url", required=True)
    ap.add_argument("--reference-url", required=True)
    ap.add_argument("--dry-run", action="store_true", help="compare only, do not stamp")
    a = ap.parse_args()
    if not (ROOT / "services" / a.service / "alembic.ini").exists():
        print(f"unknown service {a.service}")
        return 2
    if "alembic_version" in table_names(a.database_url):
        print("REFUSED: the database already has alembic_version (already stamped or migrated)")
        return 3
    if table_names(a.reference_url):
        print("REFUSED: the reference database is not empty")
        return 3
    alembic(a.service, a.reference_url, "upgrade", BASELINE)
    diffs = compare(a.database_url, a.reference_url)
    if diffs:
        print(f"REFUSED: schema differs from {BASELINE}; resolve before stamping:")
        print("\n".join(diffs))
        return 1
    print(f"MATCH: schema equals {BASELINE}")
    if a.dry_run:
        return 0
    alembic(a.service, a.database_url, "stamp", BASELINE)
    print(f"STAMPED at {BASELINE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
