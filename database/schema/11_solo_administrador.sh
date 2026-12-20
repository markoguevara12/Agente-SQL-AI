#!/bin/bash
# Bases cuyo usuario puede escribir: solo se usan en el modo administrador, con su clave.
#
# En una base ya creada se aplica a mano, una sola vez:
#   docker compose exec postgres bash /docker-entrypoint-initdb.d/11_solo_administrador.sh
set -euo pipefail

psql -v ON_ERROR_STOP=1 --single-transaction \
    -v con_user="$POSTGRES_CONNECTIONS_USER" \
    --username "$POSTGRES_USER" --dbname "$APP_DB" <<'SQL'
-- El modo administrador solo está hecho para PostgreSQL, y nunca se ofrece por MCP.
-- modo = 'administrador' es otro caso: consulta con un usuario de lectura, y administra con el
-- de .env. La pantalla Conexiones no puede asignarlo.
ALTER TABLE perfiles
    ADD COLUMN solo_administrador boolean NOT NULL DEFAULT false,
    ADD CONSTRAINT perfiles_solo_administrador_check CHECK (
        NOT solo_administrador OR (motor = 'postgresql' AND modo = 'consulta' AND NOT mcp));
COMMENT ON COLUMN perfiles.solo_administrador IS
    'Su usuario puede escribir: no se puede usar en modo consulta ni por MCP';

GRANT INSERT (solo_administrador), UPDATE (solo_administrador) ON perfiles TO :"con_user";
SQL
