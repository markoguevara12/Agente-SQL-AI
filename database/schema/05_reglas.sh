#!/bin/bash
# Reglas de negocio: lo que el usuario le enseña al agente sobre cada base conectada.
#
# Tienen su propio usuario: el de la auditoría sigue sin poder cambiar nada, y este no
# puede leer ni tocar la auditoría ni los perfiles.
#
# En una base ya creada se aplica a mano, una sola vez:
#   docker compose exec postgres bash /docker-entrypoint-initdb.d/05_reglas.sh
set -euo pipefail

psql -v ON_ERROR_STOP=1 --single-transaction \
    -v rules_user="$POSTGRES_RULES_USER" \
    -v rules_pass="$POSTGRES_RULES_PASSWORD" \
    -v db="$APP_DB" \
    --username "$POSTGRES_USER" --dbname "$APP_DB" <<'SQL'
CREATE ROLE :"rules_user" LOGIN PASSWORD :'rules_pass'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;

CREATE TABLE grupos (
    id        integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    base      varchar(40) NOT NULL REFERENCES perfiles (nombre)
                  ON UPDATE CASCADE ON DELETE CASCADE,
    -- El nombre llega al prompt: una sola línea, sin signos raros
    nombre    varchar(40) NOT NULL CHECK (nombre ~ '^[[:alnum:]][[:alnum:] ._&/-]*$'),
    patrones  text[] NOT NULL CHECK (cardinality(patrones) BETWEEN 1 AND 200),
    UNIQUE (id, base)
);
CREATE UNIQUE INDEX grupos_nombre_idx ON grupos (base, lower(nombre));
COMMENT ON COLUMN grupos.patrones IS
    'Códigos de producto exactos (BEB-0042) o prefijos terminados en asterisco (BEB-*)';

CREATE TABLE reglas (
    id        integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    base      varchar(40) NOT NULL REFERENCES perfiles (nombre)
                  ON UPDATE CASCADE ON DELETE CASCADE,
    tipo      varchar(20) NOT NULL
        CHECK (tipo IN ('stock_minimo', 'cliente_inactivo', 'venta_grande')),
    grupo_id  integer,
    codigo    varchar(40),
    valor     numeric(14, 2) NOT NULL CHECK (valor > 0),
    creada    timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (grupo_id, base) REFERENCES grupos (id, base)
        ON UPDATE CASCADE ON DELETE CASCADE,
    CHECK (grupo_id IS NULL OR codigo IS NULL),
    -- Las reglas de clientes y ventas valen para toda la base
    CHECK (tipo = 'stock_minimo' OR (grupo_id IS NULL AND codigo IS NULL)),
    -- Una sola regla de cada tipo por destino
    UNIQUE NULLS NOT DISTINCT (base, tipo, grupo_id, codigo)
);
COMMENT ON TABLE reglas IS 'Sin grupo ni código, la regla vale para toda la base';
COMMENT ON COLUMN reglas.valor IS
    'stock_minimo: avisar con menos de estas unidades; cliente_inactivo: más de estos días sin comprar; venta_grande: este monto o más';

COMMENT ON COLUMN ejecuciones.estado IS
    'propuesta: paso previo en modo administrador, o regla de negocio propuesta en el chat; aprobada: paso previo en modo administrador; ejecutada: terminó bien; rechazada: no llegó a ejecutarse; error: falló la IA o la base';

GRANT CONNECT ON DATABASE :"db" TO :"rules_user";
GRANT USAGE ON SCHEMA public TO :"rules_user";
GRANT SELECT, INSERT, UPDATE, DELETE ON grupos, reglas TO :"rules_user";
SQL
