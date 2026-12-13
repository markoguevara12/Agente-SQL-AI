import pytest

from app.security.validator import SQLNoPermitido, validar_consulta


@pytest.mark.parametrize("sql", [
    "SELECT 1",
    "SELECT * FROM ventas;",
    "WITH t AS (SELECT id FROM ventas) SELECT count(*) FROM t",
    "SELECT nombre FROM clientes UNION ALL SELECT nombre FROM proveedores",
    "(SELECT 1) UNION (SELECT 2)",
    "SELECT date_trunc('month', fecha), sum(total) OVER (ORDER BY fecha) FROM ventas",
    # Comandos dentro de un texto: son datos, no se ejecutan
    "SELECT * FROM clientes WHERE nombre = 'DROP TABLE ventas; DELETE FROM pagos'",
])
def test_permite_lecturas(sql):
    assert validar_consulta(sql)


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
])
def test_bloquea_lo_que_no_es_lectura(sql):
    with pytest.raises(SQLNoPermitido):
        validar_consulta(sql)


def test_quita_comentarios():
    assert "oculto" not in validar_consulta("SELECT 1 /* oculto */ -- oculto")
