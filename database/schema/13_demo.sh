#!/bin/bash
# Demo pública: tope de uso de la IA, operaciones revertidas y preguntas de ejemplo con su SQL.
#
# En una base ya creada se aplica a mano, una sola vez:
#   docker compose exec postgres bash /docker-entrypoint-initdb.d/13_demo.sh
set -euo pipefail

psql -v ON_ERROR_STOP=1 --single-transaction \
    -v app_user="$POSTGRES_AUDIT_USER" -v rules_user="$POSTGRES_RULES_USER" \
    --username "$POSTGRES_USER" --dbname "$APP_DB" <<'SQL'
-- Cada pregunta de un visitante y cada llamada al modelo. Se guarda un hash de la IP, no la IP.
CREATE TABLE uso_ia (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    momento    timestamptz NOT NULL DEFAULT now(),
    tipo       varchar(10) NOT NULL CHECK (tipo IN ('pregunta', 'llamada')),
    visitante  char(64) CHECK ((tipo = 'pregunta') = (visitante IS NOT NULL))
);
CREATE INDEX uso_ia_visitante ON uso_ia (visitante, momento) WHERE tipo = 'pregunta';
CREATE INDEX uso_ia_llamadas ON uso_ia (momento) WHERE tipo = 'llamada';
COMMENT ON TABLE uso_ia IS
    'Solo en la demo: tope de preguntas por visitante y de llamadas al modelo por día. Se borra a los 2 días';
GRANT SELECT, INSERT, DELETE ON uso_ia TO :"app_user";

-- En la demo, lo aprobado en modo administrador se ejecuta y se revierte
ALTER TABLE ejecuciones DROP CONSTRAINT ejecuciones_estado_check,
    ADD CONSTRAINT ejecuciones_estado_check CHECK (estado IN (
        'propuesta', 'aprobada', 'ejecutada', 'revertida', 'rechazada', 'error'));
ALTER TABLE ejecuciones DROP CONSTRAINT ejecuciones_aprobacion_check,
    ADD CONSTRAINT ejecuciones_aprobacion_check
        CHECK (modo <> 'administrador' OR estado NOT IN ('aprobada', 'ejecutada', 'revertida')
               OR (aprobado_por IS NOT NULL AND propuesta_id IS NOT NULL));
COMMENT ON COLUMN ejecuciones.estado IS
    'propuesta y aprobada: pasos previos en modo administrador; ejecutada: terminó bien; revertida: en la demo, se ejecutó y se deshizo; rechazada: no llegó a ejecutarse; error: falló la IA o la base';

-- El SQL de cada pregunta de ejemplo: en la demo se ejecuta sin llamar a la IA
ALTER TABLE preguntas_ejemplo ADD COLUMN consultas jsonb
    CHECK (consultas IS NULL OR (jsonb_typeof(consultas) = 'array'
                                 AND jsonb_array_length(consultas) = cardinality(preguntas)));
COMMENT ON COLUMN preguntas_ejemplo.consultas IS
    'Por pregunta, en el mismo orden: null, o la lista de sus partes [{"titulo", "sql"}], validadas. Se borra si cambian las preguntas';
SQL
