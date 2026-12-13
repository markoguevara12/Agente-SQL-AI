#!/bin/bash
# Base propia de la app: auditoría y perfiles de conexión. Las bases conectadas
# nunca guardan nada del agente.
#
# El usuario de la app solo puede insertar en la auditoría (ni la API ni la IA pueden
# leer, cambiar o borrar lo registrado) y leer los perfiles.
#
# En una base ya creada se aplica a mano, una sola vez. Además de crear agente_app,
# trae la auditoría que antes vivía dentro de la base de la empresa:
#   docker compose exec postgres bash /docker-entrypoint-initdb.d/03_base_app.sh
set -euo pipefail

empresa=(psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB")
app=(psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$APP_DB")

"${empresa[@]}" -v db="$APP_DB" -v app_user="$POSTGRES_AUDIT_USER" \
    -v app_pass="$POSTGRES_AUDIT_PASSWORD" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION',
              :'app_user', :'app_pass')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'app_user') \gexec
CREATE DATABASE :"db";
REVOKE ALL ON DATABASE :"db" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db" TO :"app_user";
SQL

"${app[@]}" --single-transaction -v app_user="$POSTGRES_AUDIT_USER" \
    -v pg_puerto="$POSTGRES_HOST_PORT" -v pg_base="$POSTGRES_DB" \
    -v pg_usuario="$POSTGRES_READONLY_USER" <<'SQL'
CREATE TABLE ejecuciones (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fecha         timestamptz NOT NULL DEFAULT now(),
    -- Nombre del perfil. Sin llave foránea: el registro sobrevive al perfil.
    base          varchar(40) NOT NULL,
    pregunta      text NOT NULL,
    sql           text,
    modo          varchar(20) NOT NULL CHECK (modo IN ('consulta', 'administrador')),
    estado        varchar(20) NOT NULL
        CHECK (estado IN ('propuesta', 'aprobada', 'ejecutada', 'rechazada', 'error')),
    aprobado_por  text,
    duracion_ms   integer,
    filas         integer,
    error         text,
    -- La auditoría solo admite inserciones: cada paso de una propuesta es una fila
    -- nueva, y propuesta_id las une.
    propuesta_id  uuid,
    -- En modo administrador nada llega a la base sin alguien que lo apruebe
    CONSTRAINT ejecuciones_aprobacion_check
        CHECK (modo <> 'administrador' OR estado NOT IN ('aprobada', 'ejecutada')
               OR (aprobado_por IS NOT NULL AND propuesta_id IS NOT NULL))
);
COMMENT ON COLUMN ejecuciones.estado IS
    'propuesta y aprobada: pasos previos en modo administrador; ejecutada: terminó bien; rechazada: no llegó a ejecutarse; error: falló la IA o la base';
COMMENT ON COLUMN ejecuciones.filas IS 'Filas devueltas, ya aplicado el tope, o filas afectadas';

CREATE TABLE perfiles (
    nombre         varchar(40) PRIMARY KEY CHECK (nombre ~ '^[a-z0-9_-]+$'),
    etiqueta       varchar(80) NOT NULL,
    motor          varchar(20) NOT NULL
        CHECK (motor IN ('postgresql', 'oracle', 'mysql', 'sqlserver')),
    host           varchar(255) NOT NULL,
    puerto         integer NOT NULL CHECK (puerto BETWEEN 1 AND 65535),
    base           varchar(128) NOT NULL,
    esquema        varchar(128) CHECK (esquema ~ '^[A-Za-z][A-Za-z0-9_$#]*$'),
    usuario        varchar(128) NOT NULL,
    clave_env      varchar(80) NOT NULL CHECK (clave_env ~ '^[A-Z0-9_]+_PASSWORD$'),
    modo           varchar(20) NOT NULL DEFAULT 'consulta'
        CHECK (modo IN ('consulta', 'administrador')),
    descripciones  varchar(80) CHECK (descripciones ~ '^[a-z0-9_-]+\.yaml$'),
    max_segundos   integer CHECK (max_segundos BETWEEN 1 AND 300),
    max_filas      integer CHECK (max_filas BETWEEN 1 AND 10000),
    orden          integer NOT NULL DEFAULT 100,
    -- El modo administrador solo está hecho para PostgreSQL
    CHECK (modo = 'consulta' OR motor = 'postgresql')
);
COMMENT ON COLUMN perfiles.base IS 'Base de datos; en Oracle, el nombre del servicio';
COMMENT ON COLUMN perfiles.esquema IS 'Dueño de las tablas, si no es el predeterminado de la conexión';
COMMENT ON COLUMN perfiles.usuario IS 'Usuario de solo lectura';
COMMENT ON COLUMN perfiles.clave_env IS 'Nombre de la variable de .env con la contraseña, nunca la contraseña';
COMMENT ON COLUMN perfiles.modo IS 'Modo permitido: administrador incluye consulta';
COMMENT ON COLUMN perfiles.max_segundos IS 'Vacío: usa QUERY_TIMEOUT_SECONDS';

INSERT INTO perfiles
    (nombre, etiqueta, motor, host, puerto, base, esquema, usuario, clave_env, modo,
     descripciones, orden)
VALUES
    ('postgresql', 'PostgreSQL', 'postgresql', '127.0.0.1', :pg_puerto, :'pg_base', NULL,
     :'pg_usuario', 'POSTGRES_READONLY_PASSWORD', 'administrador', NULL, 1),
    ('oracle', 'Oracle', 'oracle', '127.0.0.1', 1521, 'FREEPDB1', 'pura_vida',
     'agente_lectura', 'ORACLE_READONLY_PASSWORD', 'consulta', 'pura_vida.yaml', 2),
    ('mysql', 'MySQL', 'mysql', '127.0.0.1', 3306, 'pura_vida', NULL,
     'agente_lectura', 'MYSQL_READONLY_PASSWORD', 'consulta', 'pura_vida.yaml', 3),
    ('sqlserver', 'SQL Server', 'sqlserver', '127.0.0.1', 1433, 'pura_vida', NULL,
     'agente_lectura', 'MSSQL_READONLY_PASSWORD', 'consulta', 'pura_vida.yaml', 4);

GRANT USAGE ON SCHEMA public TO :"app_user";
GRANT INSERT ON ejecuciones TO :"app_user";
GRANT SELECT ON perfiles TO :"app_user";
SQL

# --- Mudanza de la auditoría anterior ---

vieja=$("${empresa[@]}" -Atc "SELECT to_regclass('auditoria.ejecuciones') IS NOT NULL")
if [ "$vieja" = t ]; then
    columnas="id, fecha, pregunta, sql, modo, estado, aprobado_por, duracion_ms, filas, error, propuesta_id"
    "${empresa[@]}" -c "COPY (SELECT 'postgresql', $columnas FROM auditoria.ejecuciones) TO STDOUT" |
        "${app[@]}" -c "COPY ejecuciones (base, $columnas) FROM STDIN"
    "${app[@]}" -Atc "SELECT setval(pg_get_serial_sequence('ejecuciones', 'id'), max(id)) FROM ejecuciones" >/dev/null

    huella="SELECT count(*), md5(string_agg(md5(ROW($columnas)::text), '' ORDER BY id))"
    antes=$("${empresa[@]}" -Atc "$huella FROM auditoria.ejecuciones")
    despues=$("${app[@]}" -Atc "$huella FROM ejecuciones")
    if [ "$antes" != "$despues" ]; then
        echo "La copia no coincide: la auditoría original no se borró." >&2
        exit 1
    fi
    # Sin CASCADE: si algo más usa el esquema, falla en lugar de arrastrarlo
    "${empresa[@]}" --single-transaction -v app_user="$POSTGRES_AUDIT_USER" \
        -v db="$POSTGRES_DB" <<'SQL'
DROP TABLE auditoria.ejecuciones;
DROP SCHEMA auditoria;
REVOKE CONNECT ON DATABASE :"db" FROM :"app_user";
SQL
    echo "Auditoría trasladada a $APP_DB: ${antes%%|*} registros verificados."
fi
