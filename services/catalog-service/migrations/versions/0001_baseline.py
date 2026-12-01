"""Baseline schema of catalog_db at commit dc88e72 (created by SQLAlchemy create_all).

Reproduces the existing schema only; changes nothing. Databases already created by the baseline code are
STAMPED at this revision, never upgraded, and only after infra/db/verify_and_stamp.py has proven that
their schema matches this revision (infra/db/README.md).

Revision ID: 0001_baseline
Revises:
"""
from pathlib import Path

from alembic import context, op

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parents[1] / "sql" / "0001_baseline.sql"
# children before parents (foreign keys inside this database)
DROP_ORDER = ['inventory_logs', 'books', 'categories', 'publishers']


def _run_sql(sql: str) -> None:
    if context.is_offline_mode():
        op.execute(sql)
    else:
        # raw DBAPI cursor, no bind parameters: the file is executed exactly as written
        op.get_bind().connection.cursor().execute(sql)


def upgrade() -> None:
    _run_sql(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP TABLE public.inventory_logs")
    op.execute("DROP TABLE public.books")
    op.execute("DROP TABLE public.categories")
    op.execute("DROP TABLE public.publishers")
