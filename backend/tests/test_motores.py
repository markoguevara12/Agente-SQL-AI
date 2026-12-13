"""Oracle, MySQL y SQL Server. Cada motor apagado se salta: se prueban por turnos.

    docker compose --profile oracle up -d --wait
    uv run pytest tests/test_motores.py
    uv run pytest -m ia      # la misma pregunta con la IA real, gasta consultas de Gemini
"""

import pytest
from conftest import abrir_perfil
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.agent import service
from app.agent.service import ErrorConsulta, ejecutar_editado, responder
from app.db.executor import ejecutar_consulta
from app.db.motores import MOTORES, clasificar
from app.db.relations import listar_relaciones
from app.db.schema import describir_esquema, leer_esquema
from app.security.validator import SQLNoPermitido, validar_consulta

OTROS = ["oracle", "mysql", "sqlserver"]
TABLAS = ["ventas", "pagos", "clientes", "provincias"]


@pytest.fixture(params=OTROS)
def otra(request):
    return abrir_perfil(request.param)


# --- Validación, sin base ---------------------------------------------------------------

PELIGROSAS = {
    "oracle": [
        "DELETE FROM ventas",
        "BEGIN DELETE FROM ventas; END;",
        "DECLARE x NUMBER; BEGIN NULL; END;",
        "EXECUTE IMMEDIATE 'DROP TABLE ventas'",
        "SELECT 1 FROM dual; DROP TABLE ventas",
        "SELECT * FROM ventas FOR UPDATE",
        "SELECT * FROM ventas@otra_base",
        "SELECT * FROM sys.user$",
        "SELECT * FROM all_users",
        "SELECT * FROM v$session",
        "SELECT * FROM otro.ventas",
        "SELECT utl_http.request('http://x') FROM dual",
        "SELECT dbms_xmlgen.getxml('SELECT * FROM all_users') FROM dual",
        "SELECT httpuritype('http://x').getclob() FROM dual",
        "SELECT sys_context('userenv', 'ip_address') FROM dual",
        "SELECT * FROM TABLE(dbms_output.get_lines())",
        "WITH FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END; SELECT f FROM dual",
        "SELECT secuencia.NEXTVAL FROM dual",
    ],
    "mysql": [
        "DELETE FROM ventas",
        "SELECT 1; DROP TABLE ventas",
        "SELECT 1 # inocente\n; DROP TABLE ventas",
        "SELECT * FROM ventas INTO OUTFILE '/tmp/x'",
        "SELECT id INTO @x FROM ventas",
        "SELECT @x := 1",
        "SELECT @@datadir",
        "SELECT load_file('/etc/passwd')",
        "SELECT sleep(60)",
        "SELECT benchmark(1000000000, md5('x'))",
        "SELECT get_lock('x', 60)",
        "SELECT repeat('x', 1000000000)",
        "SELECT space(1000000000)",
        "SELECT * FROM ventas LOCK IN SHARE MODE",
        "SELECT * FROM mysql.user",
        "SELECT * FROM `information_schema`.`tables`",
        "CALL borrar_todo()",
        "LOAD DATA INFILE 'x' INTO TABLE ventas",
        "REPLACE INTO ventas VALUES (1)",
        "HANDLER ventas OPEN",
    ],
    "sqlserver": [
        "DELETE FROM ventas",
        "SELECT 1; DROP TABLE ventas",
        "SELECT 1 DROP TABLE ventas",
        "SELECT * INTO copia FROM ventas",
        "EXEC xp_cmdshell 'dir'",
        "EXEC('DROP TABLE ventas')",
        "IF 1 = 1 DROP TABLE ventas",
        "WAITFOR DELAY '00:01:00'",
        "SELECT @@version",
        "SELECT * FROM OPENROWSET('SQLNCLI', 'x', 'SELECT 1')",
        "SELECT * FROM OPENQUERY(srv, 'SELECT 1')",
        "SELECT * FROM otra.dbo.ventas",
        "SELECT * FROM srv.otra.dbo.ventas",
        "SELECT * FROM sys.objects",
        "SELECT * FROM sysobjects",
        "SELECT replicate('x', 1000000000)",
        "SELECT NEXT VALUE FOR s",
        "SELECT object_definition(1)",
        "MERGE INTO ventas v USING pagos p ON v.id = p.venta_id WHEN MATCHED THEN DELETE;",
    ],
}
PERMITIDAS = {
    "oracle": [
        "SELECT TO_CHAR(fecha, 'YYYY-MM'), COUNT(*) FROM ventas GROUP BY TO_CHAR(fecha, 'YYYY-MM')",
        "SELECT * FROM pura_vida.ventas WHERE fecha >= ADD_MONTHS(TRUNC(SYSDATE), -3)",
        "SELECT SYSDATE FROM dual",
        "SELECT nombre FROM clientes ORDER BY id FETCH FIRST 5 ROWS ONLY",
        "SELECT q'[it's; DROP TABLE ventas]' FROM dual",
    ],
    "mysql": [
        "SELECT DATE_FORMAT(fecha, '%Y-%m'), COUNT(*) FROM ventas GROUP BY 1",
        "SELECT * FROM ventas WHERE fecha >= DATE_SUB(CURDATE(), INTERVAL 90 DAY) AND fecha < NOW()",
        "SELECT * FROM `pura_vida`.`ventas` LIMIT 5",
        "SELECT 'a\\'; DROP TABLE ventas; -- ' FROM ventas",
    ],
    "sqlserver": [
        "SELECT TOP 5 * FROM [dbo].[ventas] ORDER BY id",
        "SELECT CONVERT(varchar(7), fecha, 120) FROM ventas WHERE fecha >= DATEADD(day, -90, GETDATE())",
        "SELECT STRING_AGG(nombre, ', ') FROM clientes",
    ],
}
ESQUEMAS = {"oracle": ("", "pura_vida"), "mysql": ("", "pura_vida"), "sqlserver": ("", "dbo")}


def validar(motor, sql):
    return validar_consulta(sql, TABLAS, MOTORES[motor].dialecto, ESQUEMAS[motor])


@pytest.mark.parametrize("motor, sql", [(m, s) for m, lista in PELIGROSAS.items() for s in lista])
def test_bloquea_en_cada_dialecto(motor, sql):
    with pytest.raises(SQLNoPermitido):
        validar(motor, sql)


@pytest.mark.parametrize("motor, sql", [(m, s) for m, lista in PERMITIDAS.items() for s in lista])
def test_permite_en_cada_dialecto(motor, sql):
    assert validar(motor, sql)


@pytest.mark.parametrize("motor, sql, pista", [
    ("mysql", "SELECT /*+ SET_VAR(max_execution_time=0) */ * FROM ventas", "SET_VAR"),
    ("mysql", "SELECT /*!50000 sleep(5), */ id FROM ventas", "sleep"),
    ("sqlserver", "SELECT * FROM ventas WITH (TABLOCKX, HOLDLOCK)", "TABLOCKX"),
    ("oracle", "SELECT /*+ PARALLEL(64) */ * FROM ventas", "PARALLEL"),
])
def test_quita_las_pistas_al_optimizador(motor, sql, pista):
    assert pista not in validar(motor, sql)


# --- Contra cada motor ------------------------------------------------------------------


def filas(base, sql):
    """Valida y ejecuta, como la app. Los números se comparan como decimales de 2 cifras."""
    validado = validar_consulta(sql, [t.nombre for t in leer_esquema(base)],
                                base.motor.dialecto, base.esquemas)
    return normalizar(ejecutar_consulta(base, validado).filas)


def normalizar(resultado):
    return [[f"{v:.2f}" if isinstance(v, (int, float)) else str(v) for v in fila]
            for fila in resultado]


def test_el_esquema_es_el_mismo(otra, postgres):
    propio, referencia = leer_esquema(otra), leer_esquema(postgres)
    assert [t.nombre for t in propio] == [t.nombre for t in referencia]
    for tabla, esperada in zip(propio, referencia):
        assert [c.nombre for c in tabla.columnas] == [c.nombre for c in esperada.columnas]
        assert tabla.llave_primaria == esperada.llave_primaria
    assert len(listar_relaciones(propio)) == 14
    assert not any(r.deducida for r in listar_relaciones(propio))
    texto = describir_esquema(propio)
    assert "SINPE Móvil" in texto and "anulada" in texto  # llegan desde el YAML
    assert "COLLATE" not in texto and "IS NOT NULL" not in texto


def test_los_datos_son_los_mismos(otra, postgres):
    for sql in (
        "SELECT count(*), sum(total), min(id), max(id) FROM ventas",
        "SELECT count(*), sum(cantidad), sum(precio_unitario) FROM detalle_venta",
        "SELECT metodo, count(*), sum(monto) FROM pagos GROUP BY metodo ORDER BY metodo",
        "SELECT id, nombre FROM clientes WHERE id <= 50 ORDER BY id",  # tildes
    ):
        assert filas(otra, sql) == filas(postgres, sql)


def test_el_usuario_no_puede_escribir(otra):
    for sentencia in (
        "INSERT INTO categorias (id, nombre) VALUES (99, 'x')",
        "UPDATE productos SET precio = 1",
        "DELETE FROM pagos",
        "DROP TABLE pagos",
        "CREATE TABLE intrusa (id int)",
    ):
        with otra.engine.connect() as conn, pytest.raises(DBAPIError) as error:
            conn.execute(text(sentencia))
        assert clasificar(otra.perfil.motor, error.value).tipo in ("otro", "sintaxis")
    assert filas(otra, "SELECT count(*) FROM categorias") != [["0.00"]]


def test_tope_de_filas(otra):
    resultado = ejecutar_consulta(otra, "SELECT id FROM ventas", max_filas=10)
    assert (len(resultado.filas), resultado.truncado) == (10, True)


def test_tiempo_maximo(otra):
    lenta = ("SELECT count(*) FROM detalle_venta a, detalle_venta b, detalle_venta c "
             "WHERE a.cantidad + b.cantidad + c.cantidad = -1")
    with pytest.raises(DBAPIError) as error:
        ejecutar_consulta(otra, lenta, max_segundos=1)
    assert clasificar(otra.perfil.motor, error.value).tipo == "tiempo"
    # La conexión sigue sirviendo después de cortar
    assert filas(otra, "SELECT count(*) FROM provincias") == [["7.00"]]


@pytest.mark.parametrize("sql", [
    "SELECT nombrre FROM provincias",
    "SELECT region, nombre, count(*) FROM provincias GROUP BY region",
])
def test_los_errores_de_sintaxis_se_explican(otra, sql):
    registros = []
    with pytest.raises(ErrorConsulta) as error:
        ejecutar_editado(sql, None, otra, registros.append)
    assert "nombr" in str(error.value).lower()
    assert registros[0].estado == "error"


def test_un_error_que_cita_datos_no_se_muestra(otra):
    if otra.perfil.motor == "mysql":
        pytest.skip("MySQL convierte el texto a 0 en lugar de fallar")
    with pytest.raises(ErrorConsulta) as error:
        ejecutar_editado("SELECT CAST(nombre AS int) FROM provincias", None, otra,
                         lambda registro: None)
    assert "no pudo completar" in str(error.value)


def test_la_ia_recibe_las_reglas_del_motor(otra, monkeypatch):
    recibidos = []

    def completar(mensajes):
        recibidos.append(mensajes)
        return "SELECT count(*) AS total FROM provincias"

    monkeypatch.setattr("app.agent.sql_generator.completar", completar)
    respuesta = responder("¿Cuántas provincias hay?", otra, lambda registro: None)
    assert respuesta.resultado.columnas == ["total"]
    assert otra.motor.reglas in recibidos[0][0]["content"]
    assert service  # el flujo es el mismo módulo para todos los motores


# Cada pregunta con su respuesta escrita a mano en PostgreSQL. Comparar dos respuestas de la
# IA entre sí no alcanza: pueden equivocarse igual en los dos motores.
PREGUNTAS = {
    "¿Cuántas ventas no anuladas hubo por mes en 2025? Solo el mes y la cantidad.": """
        SELECT to_char(fecha, 'YYYY-MM'), count(*) FROM ventas
        WHERE estado <> 'anulada' AND extract(year FROM fecha) = 2025 GROUP BY 1""",
    "Los 5 productos con más unidades vendidas en 2025 en sucursales de Guanacaste, sin contar "
    "ventas anuladas. Solo el nombre del producto y las unidades.": """
        SELECT p.nombre, sum(d.cantidad) FROM detalle_venta d
        JOIN ventas v ON v.id = d.venta_id JOIN productos p ON p.id = d.producto_id
        JOIN sucursales s ON s.id = v.sucursal_id JOIN provincias r ON r.id = s.provincia_id
        WHERE r.nombre = 'Guanacaste' AND v.estado <> 'anulada'
          AND extract(year FROM v.fecha) = 2025
        GROUP BY p.nombre ORDER BY 2 DESC LIMIT 5""",
    "¿Cuántos productos por sucursal están por debajo del inventario mínimo? Solo el nombre de "
    "la sucursal y la cantidad.": """
        SELECT s.nombre, count(*) FROM inventario i JOIN sucursales s ON s.id = i.sucursal_id
        WHERE i.existencias < i.minimo GROUP BY s.nombre""",
    "¿Qué porcentaje de los pagos se hace por SINPE en cada provincia de la sucursal, según la "
    "cantidad de pagos? Solo provincia y porcentaje.": """
        SELECT r.nombre, round(100.0 * count(*) FILTER (WHERE p.metodo = 'sinpe') / count(*), 2)
        FROM pagos p JOIN ventas v ON v.id = p.venta_id
        JOIN sucursales s ON s.id = v.sucursal_id JOIN provincias r ON r.id = s.provincia_id
        GROUP BY r.nombre""",
    "¿Cuántos clientes no compran desde hace más de 90 días, contando solo los que compraron "
    "alguna vez y sin contar ventas anuladas? Solo la cantidad.": """
        SELECT count(*) FROM (SELECT cliente_id FROM ventas WHERE estado <> 'anulada'
        GROUP BY cliente_id HAVING max(fecha) < current_date - 90) inactivos""",
}


@pytest.mark.ia
@pytest.mark.parametrize("nombre", ["postgresql", *OTROS])
@pytest.mark.parametrize("pregunta", PREGUNTAS, ids=["mes", "top", "minimo", "sinpe", "inactivos"])
def test_la_misma_pregunta_da_la_misma_respuesta(nombre, postgres, pregunta):
    respuesta = responder(pregunta, abrir_perfil(nombre), lambda registro: None)
    print(respuesta.sql)
    esperado = ejecutar_consulta(postgres, PREGUNTAS[pregunta]).filas
    assert sorted(normalizar(respuesta.resultado.filas)) == sorted(normalizar(esperado))
