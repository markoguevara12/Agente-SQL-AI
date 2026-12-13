import pytest

from app.security.validator import SQLNoPermitido, validar_consulta

TABLAS = ["ventas", "pagos", "clientes", "proveedores", "productos"]


def validar(sql):
    return validar_consulta(sql, TABLAS)


@pytest.mark.parametrize("sql", [
    "SELECT 1",
    "SELECT * FROM ventas;",
    "WITH t AS (SELECT id FROM ventas) SELECT count(*) FROM t",
    "SELECT nombre FROM clientes UNION ALL SELECT nombre FROM proveedores",
    "(SELECT 1) UNION (SELECT 2)",
    "SELECT date_trunc('month', fecha), sum(total) OVER (ORDER BY fecha) FROM ventas",
    "SELECT * FROM public.ventas",
    "SELECT c.nombre FROM clientes c WHERE EXISTS (SELECT 1 FROM ventas v WHERE v.cliente_id = c.id)",
    "WITH RECURSIVE n AS (SELECT 1 AS i UNION ALL SELECT i + 1 FROM n WHERE i < 5) SELECT * FROM n",
    "SELECT d::date FROM generate_series('2026-01-01'::date, '2026-12-01', '1 month') AS d",
    # Funciones habituales en reportes
    "SELECT to_char(fecha, 'YYYY-MM'), extract(year FROM fecha), age(fecha) FROM ventas",
    "SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY total) FROM ventas",
    "SELECT rank() OVER (ORDER BY total), ntile(4) OVER (ORDER BY total), lag(total) OVER () FROM ventas",
    "SELECT string_agg(nombre, ', '), count(*) FILTER (WHERE id > 1), coalesce(max(id), 0) FROM clientes",
    "SELECT lpad(id::text, 8, '0'), split_part(nombre, ' ', 1), initcap(nombre) FROM clientes",
    "SELECT make_date(2026, 1, 1), width_bucket(total, 0, 100, 5), greatest(1, 2) FROM ventas",
    # Comandos dentro de un texto: son datos, no se ejecutan
    "SELECT * FROM clientes WHERE nombre = 'DROP TABLE ventas; DELETE FROM pagos'",
])
def test_permite_lecturas(sql):
    assert validar(sql)


@pytest.mark.parametrize("sql", [
    "",
    "-- solo un comentario",
    "esto no es sql (",
    "INSERT INTO provincias VALUES (8, 'X', 'X')",
    "UPDATE productos SET precio = 0",
    "DELETE FROM ventas",
    "MERGE INTO ventas v USING pagos p ON v.id = p.venta_id WHEN MATCHED THEN DELETE",
    "DROP TABLE ventas",
    "TRUNCATE ventas",
    "ALTER TABLE ventas ADD COLUMN x int",
    "CREATE TABLE x AS SELECT * FROM ventas",
    "GRANT ALL ON ventas TO PUBLIC",
    "REVOKE SELECT ON ventas FROM agente_lectura",
    "DO $$ BEGIN DELETE FROM ventas; END $$",
    "CALL borrar_todo()",
    "EXECUTE consulta",
    "COPY ventas TO '/tmp/x'",
    "SET statement_timeout = 0",
    "EXPLAIN ANALYZE DELETE FROM ventas",
    # Sentencias encadenadas
    "SELECT 1; DROP TABLE ventas",
    "SELECT 1; SELECT 2",
    "SELECT 'a;b'; DELETE FROM pagos",
    # Comentarios que esconden comandos
    "SELECT 1 /* inocente */; /* x */ DROP TABLE ventas",
    "SELECT 1; -- fin\nDELETE FROM ventas",
    "/* SELECT 1 */ DELETE FROM ventas",
    # Escritura escondida dentro de un SELECT
    "WITH b AS (DELETE FROM pagos RETURNING *) SELECT * FROM b",
    "WITH b AS (INSERT INTO pagos SELECT * FROM pagos RETURNING *) SELECT * FROM b",
    "WITH b AS (UPDATE ventas SET total = 0 RETURNING *) SELECT * FROM b",
    "SELECT * INTO copia FROM ventas",
    "SELECT * FROM ventas FOR UPDATE",
    # Funciones peligrosas
    "SELECT pg_sleep(60)",
    "SELECT pg_catalog.pg_sleep(60)",
    'SELECT "pg_sleep"(60)',
    "SELECT pg_read_file('/etc/passwd')",
    "SELECT * FROM pg_ls_dir('/')",
    "SELECT set_config('statement_timeout', '0', false)",
    "SELECT query_to_xml('DELETE FROM pagos', true, false, '')",
    "SELECT nextval('ventas_id_seq')",
    "SELECT current_setting('data_directory')",
    "SELECT funcion_desconocida(1)",
    "SELECT otro_esquema.mi_funcion(1)",
    "SELECT * FROM funcion_desconocida()",
    "SELECT * FROM ventas WHERE id = (SELECT pg_backend_pid())",
    # Textos enormes que agotarían la memoria
    "SELECT repeat('x', 1000000000)",
    "SELECT lpad('x', 1000000000)",
    "SELECT rpad('x', 1000 * 1000000)",
    # Tablas fuera del esquema
    "SELECT * FROM auditoria.ejecuciones",
    "SELECT * FROM ejecuciones",
    "SELECT * FROM information_schema.tables",
    "SELECT * FROM pg_catalog.pg_user",
    "SELECT * FROM pg_stat_activity",
    "SELECT * FROM PG_USER",
    'SELECT * FROM "pg_user"',
    "SELECT * FROM ventas, pg_user",
    "SELECT (SELECT max(usename) FROM pg_user) FROM ventas",
    "SELECT 1 UNION SELECT 1 FROM pg_user",
    # La CTE tapa el nombre por fuera, pero por dentro lee el catálogo real
    "WITH pg_user AS (SELECT * FROM pg_user) SELECT * FROM pg_user",
])
def test_bloquea_lo_que_no_es_lectura(sql):
    with pytest.raises(SQLNoPermitido):
        validar(sql)


def test_quita_comentarios():
    assert "oculto" not in validar("SELECT 1 /* oculto */ -- oculto")
