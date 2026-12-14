#!/bin/bash
# Moneda de cada base, para mostrar los montos con su símbolo. Sin moneda, van sin símbolo:
# suponer colones en una base en dólares sería mostrar un dato falso.
#
# En una base ya creada se aplica a mano, una sola vez:
#   docker compose exec postgres bash /docker-entrypoint-initdb.d/08_moneda.sh
set -euo pipefail

psql -v ON_ERROR_STOP=1 --single-transaction \
    --username "$POSTGRES_USER" --dbname "$APP_DB" <<'SQL'
ALTER TABLE perfiles ADD COLUMN moneda varchar(3) CHECK (moneda ~ '^[A-Z]{3}$');
COMMENT ON COLUMN perfiles.moneda IS 'Código ISO (CRC, USD). Vacío: los montos van sin símbolo';

-- Las cuatro bases de prueba están en colones
UPDATE perfiles SET moneda = 'CRC'
WHERE nombre IN ('postgresql', 'oracle', 'mysql', 'sqlserver') AND host = '127.0.0.1';
SQL
