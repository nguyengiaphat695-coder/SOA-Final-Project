"""Backfill + Contract for auth_db (P6-02): legacy_district, default address, password_changed_at, names, CHECKs.

Never marks a legacy account as e-mail verified. Stops with an explicit error (no automatic fix) if e-mails or phones
violate the target CHECKs. Keeps the deprecated addresses.district column (nullable) until a later cleanup revision.

Revision ID: 0003_contract
Revises: 0002_expand
"""
from pathlib import Path

from alembic import context, op

revision = "0003_contract"
down_revision = "0002_expand"
branch_labels = None
depends_on = None

SQL_DIR = Path(__file__).resolve().parents[1] / "sql"


def _run_sql(sql: str) -> None:
    if context.is_offline_mode():
        op.execute(sql)
    else:
        op.get_bind().connection.cursor().execute(sql)


def upgrade() -> None:
    _run_sql((SQL_DIR / "0003_contract.sql").read_text(encoding="utf-8"))


def downgrade() -> None:
    _run_sql((SQL_DIR / "0003_contract_down.sql").read_text(encoding="utf-8"))
