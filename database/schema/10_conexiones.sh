#!/bin/bash
# Pantalla Conexiones: perfiles creados desde la web, con su contraseña cifrada.
#
# Tiene su propio usuario, el único que puede crear y cambiar perfiles. No puede borrarlos, ni
# darles el modo administrador, ni leer la auditoría o las reglas.
#
# En una base ya creada se aplica a mano, una sola vez:
#   docker compose exec postgres bash /docker-entrypoint-initdb.d/10_conexiones.sh
set -euo pipefail

psql -v ON_ERROR_STOP=1 --single-transaction \
    -v con_user="$POSTGRES_CONNECTIONS_USER" \
    -v con_pass="$POSTGRES_CONNECTIONS_PASSWORD" \
    -v db="$APP_DB" \
    --username "$POSTGRES_USER" --dbname "$APP_DB" <<'SQL'
CREATE ROLE :"con_user" LOGIN PASSWORD :'con_pass'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;

ALTER TABLE perfiles
    ALTER COLUMN clave_env DROP NOT NULL,
    ADD COLUMN clave_cifrada text,
    ADD COLUMN activa boolean NOT NULL DEFAULT true,
    ADD CONSTRAINT perfiles_clave_check CHECK (num_nonnulls(clave_env, clave_cifrada) = 1);
COMMENT ON COLUMN perfiles.clave_cifrada IS
    'Contraseña cifrada con CONNECTIONS_KEY, que está en .env. Nunca la contraseña en claro';
COMMENT ON COLUMN perfiles.activa IS
    'Apagada, la base no se puede consultar, pero conserva sus reglas y su auditoría';

GRANT CONNECT ON DATABASE :"db" TO :"con_user";
GRANT USAGE ON SCHEMA public TO :"con_user";
GRANT SELECT ON perfiles TO :"con_user";
-- Sin la columna modo: un perfil creado desde la web es siempre de solo consulta
GRANT INSERT (nombre, etiqueta, motor, host, puerto, base, esquema, usuario, clave_cifrada, moneda)
    ON perfiles TO :"con_user";
GRANT UPDATE (etiqueta, motor, host, puerto, base, esquema, usuario, clave_env, clave_cifrada,
              moneda, activa, mcp)
    ON perfiles TO :"con_user";
SQL
