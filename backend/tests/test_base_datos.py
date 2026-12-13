"""Pruebas de integración sobre la base cargada en Docker."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError


def escalar(engine, consulta):
    with engine.connect() as conn:
        return conn.execute(text(consulta)).scalar_one()


def test_volumen(engine):
    assert escalar(engine, "SELECT count(*) FROM ventas") >= 500_000
    assert escalar(engine, "SELECT max(fecha) - min(fecha) > interval '700 days' FROM ventas")


def test_no_hay_llaves_foraneas_sin_validar(engine):
    # PostgreSQL impide huérfanos mientras las FK existan y estén validadas
    assert escalar(engine, "SELECT count(*) FROM pg_constraint WHERE contype = 'f'") == 14
    assert escalar(
        engine, "SELECT count(*) FROM pg_constraint WHERE contype = 'f' AND NOT convalidated"
    ) == 0


def test_totales_coinciden_con_el_detalle(engine):
    assert escalar(engine, """
        SELECT count(*)
        FROM ventas v
        LEFT JOIN (
            SELECT venta_id, sum(cantidad * precio_unitario * (100 - descuento) / 100) AS suma
            FROM detalle_venta GROUP BY venta_id
        ) d ON d.venta_id = v.id
        WHERE v.total IS DISTINCT FROM d.suma
    """) == 0


def test_pagos_no_superan_el_total(engine):
    assert escalar(engine, """
        SELECT count(*)
        FROM ventas v
        JOIN (SELECT venta_id, sum(monto) AS pagado FROM pagos GROUP BY venta_id) p
          ON p.venta_id = v.id
        WHERE p.pagado > v.total
    """) == 0


def test_diciembre_vende_mas_que_setiembre(engine):
    assert escalar(engine, """
        SELECT count(*) FILTER (WHERE fecha >= '2025-12-01' AND fecha < '2025-12-31')
             > 1.2 * count(*) FILTER (WHERE fecha >= '2025-09-01' AND fecha < '2025-10-01')
        FROM ventas
    """)


@pytest.mark.parametrize("consulta", [
    "SELECT count(*) FROM inventario WHERE existencias < minimo",
    """SELECT count(*) FROM clientes c WHERE NOT EXISTS (
           SELECT 1 FROM ventas v
           WHERE v.cliente_id = c.id AND v.fecha > CURRENT_DATE - 90)""",
])
def test_las_preguntas_de_la_demo_tienen_respuesta(engine, consulta):
    assert escalar(engine, consulta) > 0


@pytest.mark.parametrize("sentencia", [
    "INSERT INTO provincias (nombre, region) VALUES ('X', 'X')",
    "UPDATE productos SET precio = 1",
    "DELETE FROM pagos",
    "TRUNCATE pagos",
    "DROP TABLE pagos",
    "CREATE TABLE prueba (id int)",
    "CREATE TEMP TABLE prueba (id int)",
])
def test_el_usuario_de_lectura_no_puede_escribir(engine, sentencia):
    """Debe fallar por permisos, aun si la sesión desactiva el modo de solo lectura."""
    with engine.connect() as conn:
        conn.execute(text("SET TRANSACTION READ WRITE"))
        with pytest.raises(ProgrammingError) as error:
            conn.execute(text(sentencia))
        assert error.value.orig.sqlstate == "42501"  # insufficient_privilege
        conn.rollback()
