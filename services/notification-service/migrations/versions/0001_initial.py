"""Initial notification_db schema (new database of the new Notification Service).

notification_db has no legacy data, so its first revision is the approved target schema
(identical to infra/db/target/notification_db.sql, checked by tests/db/test_migrations.py).

Revision ID: 0001_initial
Revises:
"""
from pathlib import Path

from alembic import context, op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parents[1] / "sql" / "0001_initial.sql"
# children before parents (foreign keys inside this database)
DROP_ORDER = ['notifications']


def _run_sql(sql: str) -> None:
    if context.is_offline_mode():
        op.execute(sql)
    else:
        # raw DBAPI cursor, no bind parameters: the file is executed exactly as written
        op.get_bind().connection.cursor().execute(sql)


def upgrade() -> None:
    _run_sql(SQL_FILE.read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP TABLE notifications")
