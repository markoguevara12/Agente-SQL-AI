#!/bin/bash
# Registro de auditoría y el usuario que lo escribe. Ese usuario solo puede
# insertar: ni la API ni la IA pueden leer, cambiar o borrar lo registrado.
#
# En una base ya creada se aplica a mano, una sola vez:
#   docker compose exec postgres bash /docker-entrypoint-initdb.d/03_auditoria.sh
set -euo pipefail

psql -v ON_ERROR_STOP=1 --single-transaction \
    -v audit_user="$POSTGRES_AUDIT_USER" \
    -v audit_pass="$POSTGRES_AUDIT_PASSWORD" \
    -v db="$POSTGRES_DB" \
    --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
CREATE SCHEMA auditoria;

CREATE TABLE auditoria.ejecuciones (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fecha         timestamptz NOT NULL DEFAULT now(),
    pregunta      text NOT NULL,
    sql           text,
    modo          varchar(20) NOT NULL CHECK (modo IN ('consulta', 'administrador')),
    estado        varchar(20) NOT NULL CHECK (estado IN ('ejecutada', 'rechazada', 'error')),
    aprobado_por  text,
    duracion_ms   integer,
    filas         integer,
    error         text,
    -- En modo administrador nada llega a la base sin alguien que lo apruebe
    CHECK (modo <> 'administrador' OR estado = 'rechazada' OR aprobado_por IS NOT NULL)
);

COMMENT ON COLUMN auditoria.ejecuciones.estado IS
    'ejecutada: devolvió resultado; rechazada: no llegó a ejecutarse; error: falló la IA o la base';
COMMENT ON COLUMN auditoria.ejecuciones.filas IS 'Filas devueltas, ya aplicado el tope';

CREATE ROLE :"audit_user" LOGIN PASSWORD :'audit_pass'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
GRANT CONNECT ON DATABASE :"db" TO :"audit_user";
GRANT USAGE ON SCHEMA auditoria TO :"audit_user";
GRANT INSERT ON auditoria.ejecuciones TO :"audit_user";
SQL
