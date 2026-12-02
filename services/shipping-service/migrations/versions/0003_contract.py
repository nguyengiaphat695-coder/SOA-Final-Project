"""Apply the target Shipping schema on an empty database.

Baseline event IDs and actor data cannot be mapped without approved evidence.
Both directions refuse populated tables under the same lock as the DDL.
"""
from pathlib import Path

from alembic import context, op

revision = "0003_contract"
down_revision = "0002_expand"
branch_labels = None
depends_on = None

SQL = Path(__file__).resolve().parents[1] / "sql"


def run(sql):
    if context.is_offline_mode():
        op.execute(sql)
    else:
        op.get_bind().connection.cursor().execute(sql)


def upgrade():
    run((SQL / "0003_contract.sql").read_text(encoding="utf-8"))


def downgrade():
    contract = (SQL / "0003_contract.sql").read_text(encoding="utf-8")
    guard = contract.split("CREATE FUNCTION", 1)[0]
    run(guard + "DROP FUNCTION reject_modification();\n" +
        (SQL / "0001_baseline.sql").read_text(encoding="utf-8") +
        (SQL / "0002_expand.sql").read_text(encoding="utf-8"))
