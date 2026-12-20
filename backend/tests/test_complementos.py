"""Totales sobre todos los datos y gráfico con «Otros», calculados por la base."""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.agent import complementos as comp
from app.agent.service import ejecutar_editado
from app.api.ask import get_auditor
from app.db.bases import Base
from app.main import app
from app.security.validator import validar_consulta

client = TestClient(app)

# Más de 20 clientes: el gráfico necesita «Otros»
POR_CLIENTE = ("SELECT c.nombre AS cliente, count(*) AS cantidad_ventas FROM ventas v "
               "JOIN clientes c ON c.id = v.cliente_id GROUP BY c.nombre "
               "ORDER BY cantidad_ventas DESC")


@pytest.fixture
def corta(postgres):
    """La misma base con un tope de 3 filas: el resultado llega cortado."""
    return Base(replace(postgres.perfil, max_filas=3), postgres.engine)


def directo(postgres, sql):
    with postgres.engine.connect() as conn:
        return conn.execute(text(sql)).all()


def test_los_totales_no_salen_de_las_filas_cortadas(corta, postgres):
    registros = []
    respuesta = ejecutar_editado(POR_CLIENTE, "Ventas por cliente", corta, registros.append)
    assert respuesta.resultado.truncado and len(respuesta.resultado.filas) == 3
    clientes = directo(postgres, "SELECT count(DISTINCT c.nombre) FROM ventas v "
                               "JOIN clientes c ON c.id = v.cliente_id")[0][0]
    ventas = directo(postgres, "SELECT count(*) FROM ventas")[0][0]
    extra = respuesta.complementos
    assert extra.filas == clientes
    totales = extra.totales["cantidad_ventas"]
    assert totales.suma == ventas  # todas las ventas, no las de los 3 primeros clientes
    assert totales.suma > sum(f[1] for f in respuesta.resultado.filas)
    assert totales.promedio == pytest.approx(ventas / clientes)
    # Cada consulta extra pasó por security/ y quedó auditada
    assert [r.pregunta for r in registros if r.estado == "ejecutada"] == [
        "[SQL manual] Ventas por cliente", "[SQL manual] Ventas por cliente (totales)",
        "[SQL manual] Ventas por cliente (gráfico)"]


def test_el_grafico_junta_el_resto_en_otros(postgres):
    respuesta = ejecutar_editado(POR_CLIENTE, None, postgres, lambda r: None)
    extra = respuesta.complementos
    assert extra.otros and extra.filas > comp.MAX_CATEGORIAS
    filas = extra.grafico_filas
    assert len(filas) == comp.TOP_GRAFICO + 1
    assert filas[-1][0] == comp.OTROS
    top = directo(postgres, POR_CLIENTE)
    assert [f[1] for f in filas[:-1]] == [f[1] for f in top[:comp.TOP_GRAFICO]]
    # «Otros» suma exactamente lo que no entró: el total no cambia
    assert sum(f[1] for f in filas) == sum(f[1] for f in top)


def test_pocas_categorias_no_llevan_otros(postgres):
    sql = ("SELECT p.nombre AS provincia, count(*) AS sucursales FROM sucursales s "
           "JOIN provincias p ON p.id = s.provincia_id GROUP BY p.nombre")
    extra = ejecutar_editado(sql, None, postgres, lambda r: None).complementos
    assert extra.grafico_filas is None and not extra.otros
    assert extra.totales["sucursales"].suma == directo(
        postgres, "SELECT count(*) FROM sucursales")[0][0]


def test_una_fila_no_necesita_totales(postgres):
    extra = ejecutar_editado("SELECT count(*) AS n FROM ventas", None, postgres,
                             lambda r: None).complementos
    assert extra is None


@pytest.mark.parametrize("dialecto", ["postgres", "oracle", "mysql", "tsql"])
def test_las_consultas_extra_pasan_la_validacion(dialecto):
    tablas = ["ventas", "clientes"]
    sql = validar_consulta(POR_CLIENTE, tablas, dialecto)
    totales = comp.sql_de_totales(sql, dialecto, ["cantidad_ventas"])
    grafico = comp.sql_de_grafico(sql, dialecto, ["cliente", "cantidad_ventas"], 0, [1],
                                  [False, True])
    for extra in (totales, grafico):
        validar_consulta(extra, tablas, dialecto)
    assert "ORDER BY cantidad_ventas" not in totales  # el orden sobra sin LIMIT


def test_con_limit_los_totales_son_del_top(postgres):
    """«Los 5 clientes con más ventas»: el total es de esos 5, no de todos."""
    sql = POR_CLIENTE + " LIMIT 5"
    extra = ejecutar_editado(sql, None, postgres, lambda r: None).complementos
    assert extra.filas == 5
    assert extra.totales["cantidad_ventas"].suma == sum(f[1] for f in directo(postgres, sql))


def test_la_api_manda_el_grafico_y_las_filas_totales(engine):
    app.dependency_overrides[get_auditor] = lambda: lambda registro: None
    try:
        cuerpo = client.post("/execute", json={"sql": POR_CLIENTE}).json()
    finally:
        app.dependency_overrides.clear()
    assert cuerpo["total_rows"] > comp.MAX_CATEGORIAS
    assert cuerpo["chart"]["others"] is True
    assert cuerpo["chart"]["rows"][-1][0] == "Otros"
    total = next(k for k in cuerpo["kpis"][1] if k["label"] == "Total")
    filas = f"{cuerpo['total_rows']:,}".replace(",", "\u00a0")
    assert total["detail"] == f"de las {filas} filas"
