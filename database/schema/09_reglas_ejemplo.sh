#!/bin/bash
# Reglas de negocio de ejemplo para las bases de prueba, así la pantalla Reglas no arranca vacía.
# No toca las bases que ya tienen reglas o grupos.
#
# En una base ya creada se aplica a mano:
#   docker compose exec postgres bash /docker-entrypoint-initdb.d/09_reglas_ejemplo.sh
set -euo pipefail

psql -v ON_ERROR_STOP=1 --single-transaction \
    --username "$POSTGRES_USER" --dbname "$APP_DB" <<'SQL'
CREATE TEMP TABLE vacias ON COMMIT DROP AS
SELECT nombre AS base FROM perfiles p
WHERE nombre IN ('postgresql', 'oracle', 'mysql', 'sqlserver') AND host = '127.0.0.1'
  AND NOT EXISTS (SELECT 1 FROM reglas r WHERE r.base = p.nombre)
  AND NOT EXISTS (SELECT 1 FROM grupos g WHERE g.base = p.nombre);

INSERT INTO grupos (base, nombre, patrones) SELECT base, 'Bebidas', ARRAY['BEB-*'] FROM vacias;

INSERT INTO reglas (base, tipo, grupo_id, valor)
SELECT v.base, 'stock_minimo', g.id, 20 FROM vacias v JOIN grupos g USING (base)
UNION ALL SELECT base, 'cliente_inactivo', NULL, 90 FROM vacias
UNION ALL SELECT base, 'venta_grande', NULL, 500000 FROM vacias;
SQL
