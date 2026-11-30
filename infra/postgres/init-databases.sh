#!/bin/sh
set -e

create_service_database() {
    psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
        -v db_name="$1" -v db_user="$2" -v db_password="$3" <<'EOSQL'
CREATE USER :"db_user" WITH PASSWORD :'db_password';
CREATE DATABASE :"db_name" OWNER :"db_user";
REVOKE ALL ON DATABASE :"db_name" FROM PUBLIC;
GRANT ALL PRIVILEGES ON DATABASE :"db_name" TO :"db_user";
\connect :db_name
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT ALL ON SCHEMA public TO :"db_user";
EOSQL
}

create_service_database "${AUTH_DB_NAME:?}" "${AUTH_DB_USER:?}" "${AUTH_DB_PASSWORD:?}"
create_service_database "${CATALOG_DB_NAME:?}" "${CATALOG_DB_USER:?}" "${CATALOG_DB_PASSWORD:?}"
create_service_database "${ORDER_DB_NAME:?}" "${ORDER_DB_USER:?}" "${ORDER_DB_PASSWORD:?}"
create_service_database "${SHIPPING_DB_NAME:?}" "${SHIPPING_DB_USER:?}" "${SHIPPING_DB_PASSWORD:?}"
create_service_database "${PAYMENT_DB_NAME:?}" "${PAYMENT_DB_USER:?}" "${PAYMENT_DB_PASSWORD:?}"
