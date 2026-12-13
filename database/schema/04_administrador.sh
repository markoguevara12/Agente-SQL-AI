#!/bin/bash
# Usuario del modo administrador: dueño de las tablas de la empresa, sin ser
# superusuario. No puede tocar la auditoría ni los usuarios.
#
# En una base ya creada se aplica a mano, una sola vez:
#   docker compose exec postgres bash /docker-entrypoint-initdb.d/04_administrador.sh
set -euo pipefail

psql -v ON_ERROR_STOP=1 --single-transaction \
    -v admin_user="$POSTGRES_ADMIN_USER" \
    -v admin_pass="$POSTGRES_ADMIN_PASSWORD" \
    -v ro_user="$POSTGRES_READONLY_USER" \
    -v db="$POSTGRES_DB" \
    --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
CREATE ROLE :"admin_user" LOGIN PASSWORD :'admin_pass'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
GRANT CONNECT ON DATABASE :"db" TO :"admin_user";
GRANT USAGE, CREATE ON SCHEMA public TO :"admin_user";

-- ALTER, DROP y CREATE INDEX exigen ser dueño de la tabla
SELECT format('ALTER TABLE public.%I OWNER TO %I', tablename, :'admin_user')
FROM pg_tables WHERE schemaname = 'public' \gexec

-- Lo que cree el administrador también se puede consultar en modo lectura
ALTER DEFAULT PRIVILEGES FOR ROLE :"admin_user" IN SCHEMA public
    GRANT SELECT ON TABLES TO :"ro_user";

-- La auditoría solo admite inserciones: cada paso de una propuesta es una fila
-- nueva, y propuesta_id las une.
ALTER TABLE auditoria.ejecuciones ADD COLUMN propuesta_id uuid;
ALTER TABLE auditoria.ejecuciones DROP CONSTRAINT ejecuciones_estado_check;
ALTER TABLE auditoria.ejecuciones ADD CONSTRAINT ejecuciones_estado_check
    CHECK (estado IN ('propuesta', 'aprobada', 'ejecutada', 'rechazada', 'error'));
ALTER TABLE auditoria.ejecuciones DROP CONSTRAINT ejecuciones_check;
ALTER TABLE auditoria.ejecuciones ADD CONSTRAINT ejecuciones_aprobacion_check
    CHECK (modo <> 'administrador' OR estado NOT IN ('aprobada', 'ejecutada')
           OR (aprobado_por IS NOT NULL AND propuesta_id IS NOT NULL));
COMMENT ON COLUMN auditoria.ejecuciones.estado IS
    'propuesta y aprobada: pasos previos en modo administrador; ejecutada: terminó bien; rechazada: no llegó a ejecutarse; error: falló la IA o la base';
SQL
