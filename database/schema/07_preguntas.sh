#!/bin/bash
# Preguntas de ejemplo de cada base: la IA las propone una vez a partir del esquema, y la
# pantalla de inicio las lee de acá para no gastar otra llamada.
#
# Las maneja el mismo usuario que las reglas de negocio.
#
# En una base ya creada se aplica a mano, una sola vez:
#   docker compose exec postgres bash /docker-entrypoint-initdb.d/07_preguntas.sh
set -euo pipefail

psql -v ON_ERROR_STOP=1 --single-transaction -v rules_user="$POSTGRES_RULES_USER" \
    --username "$POSTGRES_USER" --dbname "$APP_DB" <<'SQL'
CREATE TABLE preguntas_ejemplo (
    base       varchar(40) PRIMARY KEY REFERENCES perfiles (nombre)
                   ON UPDATE CASCADE ON DELETE CASCADE,
    preguntas  text[] NOT NULL CHECK (cardinality(preguntas) BETWEEN 1 AND 6),
    esquema    char(64) NOT NULL,
    creadas    timestamptz NOT NULL DEFAULT now()
);
COMMENT ON COLUMN preguntas_ejemplo.esquema IS
    'SHA-256 del esquema con el que se generaron: si cambia, se generan de nuevo';

GRANT SELECT, INSERT, UPDATE ON preguntas_ejemplo TO :"rules_user";
SQL
