"""Alembic environment for notification-service: migrates only the notification_db database (database-per-service).

Connection: MIGRATION_DATABASE_URL (preferred) or DATABASE_URL. The service's asyncpg URL is converted to the
synchronous psycopg driver used for migrations. If MIGRATION_EXPECTED_DB is set, the run is refused when connected
to any other database (protects against applying this history to another service's database).
Revisions are plain SQL/ops and do not import the service code.
"""
import logging.config
import os

from alembic import context
from sqlalchemy import create_engine, pool, text

SERVICE = "notification-service"
config = context.config
if config.config_file_name:
    logging.config.fileConfig(config.config_file_name)


def database_url() -> str:
    url = os.environ.get("MIGRATION_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit(f"{SERVICE}: MIGRATION_DATABASE_URL is not set")
    for prefix in ("postgresql+asyncpg://", "postgresql+psycopg2://", "postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def run_migrations_offline() -> None:
    context.configure(url=database_url(), literal_binds=True, transaction_per_migration=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(database_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        actual = connection.execute(text("select current_database()")).scalar_one()
        connection.commit()
        expected = os.environ.get("MIGRATION_EXPECTED_DB")
        if expected and actual != expected:
            raise SystemExit(f"{SERVICE}: refusing to migrate database {actual!r} (expected {expected!r})")
        context.configure(connection=connection, transaction_per_migration=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
