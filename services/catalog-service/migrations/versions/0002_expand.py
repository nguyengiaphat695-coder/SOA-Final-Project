"""Expand step 1 of the baseline -> target migration for catalog_db (additive, baseline-compatible).

Creates target tables that do not exist yet (authors, book_authors, reviews, review_moderations, stock_reservations, stock_reservation_items) and adds missing target columns to existing tables
as NULLABLE columns without defaults or constraints (18 columns). Existing columns, types, constraints and
data are untouched, so the baseline service code keeps working (verified by the baseline regression tests).
Data migration and constraint tightening (NOT VALID -> VALIDATE) are later revisions that depend on the
manual-review list of docs/P6_00_VERIFICATION_REPORT.md.

Revision ID: 0002_expand
Revises: 0001_baseline
"""
from pathlib import Path

from alembic import context, op

revision = "0002_expand"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None

SQL_DIR = Path(__file__).resolve().parents[1] / "sql"


def _run_sql(sql: str) -> None:
    if context.is_offline_mode():
        op.execute(sql)
    else:
        op.get_bind().connection.cursor().execute(sql)


def upgrade() -> None:
    _run_sql((SQL_DIR / "0002_expand.sql").read_text(encoding="utf-8"))


def downgrade() -> None:
    _run_sql((SQL_DIR / "0002_expand_down.sql").read_text(encoding="utf-8"))
