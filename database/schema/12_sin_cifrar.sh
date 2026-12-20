#!/bin/bash
# Conexiones sin cifrar, aceptadas a conciencia desde la pantalla Conexiones.
#
# En una base ya creada se aplica a mano, una sola vez:
#   docker compose exec postgres bash /docker-entrypoint-initdb.d/12_sin_cifrar.sh
set -euo pipefail

psql -v ON_ERROR_STOP=1 --single-transaction \
    -v con_user="$POSTGRES_CONNECTIONS_USER" \
    --username "$POSTGRES_USER" --dbname "$APP_DB" <<'SQL'
ALTER TABLE perfiles ADD COLUMN sin_cifrar boolean NOT NULL DEFAULT false;
COMMENT ON COLUMN perfiles.sin_cifrar IS
    'Fuera de esta máquina: acepta conectar sin cifrar (PostgreSQL y MySQL) o sin verificar el certificado (SQL Server)';

GRANT INSERT (sin_cifrar), UPDATE (sin_cifrar) ON perfiles TO :"con_user";
SQL
