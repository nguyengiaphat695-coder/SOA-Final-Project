#!/bin/sh
# Creates one database + one login role per service. Idempotent (P6-00):
#  - runs automatically on an EMPTY volume (docker-entrypoint-initdb.d), and
#  - can be re-run on an EXISTING volume to add a missing database (e.g. notification_db) without deleting anything:
#      docker compose up -d postgres
#      docker compose exec -T postgres sh /docker-entrypoint-initdb.d/01-init-databases.sh
# Existing roles keep their password; existing databases and data are never dropped or altered.
set -e

create_service_database() {
    psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
        -v db_name="$1" -v db_user="$2" -v db_password="$3" <<'EOSQL'
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'db_user', :'db_password')
 WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'db_user') \gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'db_name', :'db_user')
 WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = :'db_name') \gexec
REVOKE ALL ON DATABASE :"db_name" FROM PUBLIC;
GRANT ALL PRIVILEGES ON DATABASE :"db_name" TO :"db_user";
\connect :db_name
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT ALL ON SCHEMA public TO :"db_user";
EOSQL
    echo "[init-databases] ready: $1"
}

create_service_database "${AUTH_DB_NAME:?}" "${AUTH_DB_USER:?}" "${AUTH_DB_PASSWORD:?}"
create_service_database "${CATALOG_DB_NAME:?}" "${CATALOG_DB_USER:?}" "${CATALOG_DB_PASSWORD:?}"
create_service_database "${ORDER_DB_NAME:?}" "${ORDER_DB_USER:?}" "${ORDER_DB_PASSWORD:?}"
create_service_database "${SHIPPING_DB_NAME:?}" "${SHIPPING_DB_USER:?}" "${SHIPPING_DB_PASSWORD:?}"
create_service_database "${PAYMENT_DB_NAME:?}" "${PAYMENT_DB_USER:?}" "${PAYMENT_DB_PASSWORD:?}"

# Notification Service (target design). Optional until the service exists: an older .env without
# NOTIFICATION_DB_PASSWORD keeps working and simply skips this database.
if [ -n "${NOTIFICATION_DB_PASSWORD:-}" ]; then
    create_service_database "${NOTIFICATION_DB_NAME:-notification_db}" "${NOTIFICATION_DB_USER:-notification_user}" "$NOTIFICATION_DB_PASSWORD"
else
    echo "[init-databases] NOTIFICATION_DB_PASSWORD not set: notification database skipped"
fi
