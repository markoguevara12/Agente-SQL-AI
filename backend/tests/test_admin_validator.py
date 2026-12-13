import pytest

from app.security.admin_validator import validar_administrador
from app.security.validator import SQLNoPermitido

TABLAS = ["ventas", "pagos", "productos", "categorias", "provincias"]


@pytest.mark.parametrize("sql, tipo, objetivos", [
    ("SELECT * FROM ventas", "lectura", ()),
    ("INSERT INTO provincias (nombre) VALUES ('x')", "datos", ("provincias",)),
    ("UPDATE productos SET precio = 1 WHERE id = 2", "datos", ("productos",)),
    ("CREATE INDEX ix ON ventas (fecha)", "estructura", ("ventas",)),
    ("CREATE TABLE notas (id int PRIMARY KEY, venta_id int REFERENCES ventas (id))",
     "estructura", ("notas",)),
    ("CREATE VIEW v AS SELECT * FROM ventas", "estructura", ("v",)),
    ("ALTER TABLE ventas ADD COLUMN nota text", "estructura", ("ventas",)),
    ("ANALYZE ventas", "mantenimiento", ("ventas",)),
    ("vacuum analyze public.ventas;", "mantenimiento", ("ventas",)),
])
def test_permite_sin_confirmacion_escrita(sql, tipo, objetivos):
    operacion = validar_administrador(sql, TABLAS)
    assert (operacion.tipo, operacion.objetivos, operacion.riesgo) == (tipo, objetivos, None)


@pytest.mark.parametrize("sql", [
    "DELETE FROM pagos WHERE id = 1",
    "DELETE FROM pagos",
    "UPDATE productos SET precio = 1",
    "TRUNCATE ventas, pagos",
    "DROP TABLE ventas",
    "DROP INDEX ix",
    "ALTER TABLE ventas DROP COLUMN total",
    "ALTER TABLE ventas ALTER COLUMN total TYPE int",
    "ALTER TABLE ventas RENAME TO v2",
    "CREATE OR REPLACE VIEW v AS SELECT * FROM ventas",
    "INSERT INTO provincias (id) VALUES (1) ON CONFLICT (id) DO UPDATE SET nombre = 'x'",
    "MERGE INTO ventas v USING pagos p ON v.id = p.venta_id WHEN MATCHED THEN DELETE",
])
def test_lo_destructivo_exige_confirmacion(sql):
    assert validar_administrador(sql, TABLAS).riesgo


@pytest.mark.parametrize("sql", [
    # Más de una sentencia, o una escondida dentro de otra
    "UPDATE productos SET precio = 1 WHERE id = 1; DROP TABLE ventas",
    "ANALYZE ventas; DROP TABLE ventas",
    "WITH b AS (DELETE FROM pagos RETURNING *) INSERT INTO pagos SELECT * FROM b",
    "WITH b AS (DELETE FROM pagos RETURNING *) SELECT * FROM b",
    "/* inofensivo */ DROP TABLE ventas; -- fin\nDROP TABLE pagos",
    # Efectos que no se le muestran a quien aprueba
    "DROP TABLE ventas CASCADE",
    "TRUNCATE ventas CASCADE",
    "ALTER TABLE ventas DROP COLUMN total CASCADE",
    # Auditoría y catálogo
    "DELETE FROM auditoria.ejecuciones",
    "DROP TABLE auditoria.ejecuciones",
    "TRUNCATE auditoria.ejecuciones",
    "INSERT INTO ventas SELECT * FROM auditoria.ejecuciones",
    "CREATE TABLE auditoria.x (id int)",
    "CREATE INDEX ix ON auditoria.ejecuciones (id)",
    "VACUUM auditoria.ejecuciones",
    "UPDATE pg_catalog.pg_authid SET rolsuper = true",
    "ALTER TABLE ventas SET SCHEMA auditoria",
    "DROP SCHEMA auditoria",
    # Permisos, roles y código en el servidor
    "GRANT ALL ON ventas TO agente_lectura",
    "REVOKE ALL ON ventas FROM agente_lectura",
    "CREATE ROLE x SUPERUSER",
    "ALTER ROLE agente_admin SUPERUSER",
    "DROP ROLE agente_auditoria",
    "ALTER TABLE ventas OWNER TO x",
    "ALTER TABLE ventas DISABLE TRIGGER ALL",
    "CREATE FUNCTION f() RETURNS int AS $$ SELECT 1 $$ LANGUAGE sql",
    "CREATE TRIGGER t BEFORE INSERT ON ventas EXECUTE FUNCTION f()",
    "CREATE EXTENSION dblink",
    "DO $$ BEGIN DROP TABLE ventas; END $$",
    "COPY ventas TO PROGRAM 'rm -rf /'",
    "SET ROLE pura_vida_owner",
    "UPDATE ventas SET estado = pg_read_file('/etc/passwd') WHERE id = 1",
    "INSERT INTO provincias (nombre) SELECT query_to_xml('DROP TABLE ventas', true, true, '')",
    # Otros
    "CREATE INDEX CONCURRENTLY ix ON ventas (fecha)",
    "UPDATE inexistente SET a = 1",
    "ANALYZE",
    "",
    "no es sql (",
])
def test_rechaza(sql):
    with pytest.raises(SQLNoPermitido):
        validar_administrador(sql, TABLAS)


def test_un_comando_dentro_de_un_texto_es_solo_texto():
    operacion = validar_administrador(
        "INSERT INTO provincias (nombre) VALUES ('x''); DROP TABLE ventas; --')", TABLAS)
    assert operacion.objetivos == ("provincias",)
    assert operacion.riesgo is None


def test_quita_los_comentarios():
    sql = validar_administrador("UPDATE productos SET precio = 1 -- , costo = 2\nWHERE id = 1",
                                TABLAS).sql
    assert "costo" not in sql and "WHERE" in sql
