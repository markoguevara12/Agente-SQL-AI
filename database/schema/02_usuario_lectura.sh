#!/bin/bash
# Crea el usuario de solo lectura que usa el modo consulta.
set -euo pipefail

psql -v ON_ERROR_STOP=1 \
    -v ro_user="$POSTGRES_READONLY_USER" \
    -v ro_pass="$POSTGRES_READONLY_PASSWORD" \
    -v db="$POSTGRES_DB" \
    --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
CREATE ROLE :"ro_user" LOGIN PASSWORD :'ro_pass'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;

-- Segunda barrera: la protección real son los GRANT, porque el propio
-- usuario podría cambiar estos dos parámetros en su sesión.
ALTER ROLE :"ro_user" SET default_transaction_read_only = on;
ALTER ROLE :"ro_user" SET statement_timeout = '30s';

REVOKE ALL ON DATABASE :"db" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db" TO :"ro_user";
GRANT USAGE ON SCHEMA public TO :"ro_user";
GRANT SELECT ON ALL TABLES IN SCHEMA public TO :"ro_user";
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO :"ro_user";
SQL
