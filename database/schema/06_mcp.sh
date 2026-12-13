#!/bin/bash
# Servidor MCP: qué bases puede usar un asistente externo, y de dónde vino cada ejecución.
#
# Un perfil nuevo queda siempre sin acceso por MCP. Habilitarlo autoriza a que los resultados
# de sus consultas lleguen al asistente conectado:
#   UPDATE perfiles SET mcp = true WHERE nombre = '...';
#
# En una base ya creada se aplica a mano, una sola vez:
#   docker compose exec postgres bash /docker-entrypoint-initdb.d/06_mcp.sh
set -euo pipefail

psql -v ON_ERROR_STOP=1 --single-transaction \
    --username "$POSTGRES_USER" --dbname "$APP_DB" <<'SQL'
ALTER TABLE perfiles ADD COLUMN mcp boolean NOT NULL DEFAULT false;
COMMENT ON COLUMN perfiles.mcp IS
    'Habilitado para el servidor MCP, siempre en modo consulta. Apagado salvo que se encienda a mano';

-- Solo las cuatro bases de prueba, que son ficticias y locales
UPDATE perfiles SET mcp = true
WHERE nombre IN ('postgresql', 'oracle', 'mysql', 'sqlserver') AND host = '127.0.0.1';

-- Todo lo registrado hasta ahora vino de la web
ALTER TABLE ejecuciones
    ADD COLUMN origen varchar(10) NOT NULL DEFAULT 'web' CHECK (origen IN ('web', 'mcp')),
    -- El modo administrador no existe por MCP
    ADD CONSTRAINT ejecuciones_mcp_check CHECK (origen <> 'mcp' OR modo = 'consulta');
COMMENT ON COLUMN ejecuciones.estado IS
    'propuesta: paso previo en modo administrador, regla de negocio propuesta en el chat, o SQL generado por MCP sin ejecutar; aprobada: paso previo en modo administrador; ejecutada: terminó bien; rechazada: no llegó a ejecutarse; error: falló la IA o la base';
SQL
