"""Cifras clave de un resultado. No usan la base ni la IA."""

from datetime import date

import pytest

from app.agent.complementos import Complementos, Totales
from app.agent.dashboard import leer_consulta
from app.agent.presentation import presentar
from app.db.executor import Resultado

HOY = date(2026, 12, 13)
SQL = "SELECT a, b FROM t GROUP BY a"


def leer(columnas, filas, sql=SQL, truncado=False, decimales=False):
    resultado = Resultado(columnas, filas, truncado, 1, [decimales] * len(columnas))
    return presentar(resultado, "CRC", sql, "postgres", HOY)


def cifras(presentacion, columna=-1):
    return {t.etiqueta: (t.texto.replace(" ", " "), t.detalle)
            for t in presentacion.tarjetas[columna]}


MESES = [["2026-09", 100], ["2026-10", 200], ["2026-11", 150], ["2026-12", 20]]


def test_serie_por_mes_no_compara_el_mes_sin_terminar():
    p = leer(["mes", "ventas"], MESES)
    assert cifras(p) == {
        "Total": ("470", "setiembre de 2026 a diciembre de 2026"),
        "Promedio": ("150", "por período completo"),
        "Máximo": ("200", "octubre de 2026"),
        "Variación": ("25,00 %", "noviembre de 2026 contra octubre de 2026"),
    }
    variacion = p.tarjetas[1][-1]
    assert (variacion.variacion.sentido, variacion.variacion.buena) == ("down", False)
    assert variacion.serie == [100, 200, 150]
    assert "el de setiembre de 2026 (100)" in p.resumen
    assert p.resumen.endswith("No cuenta diciembre de 2026, con datos incompletos.")


@pytest.mark.parametrize("filtro, cortado", [
    ("fecha >= CURRENT_DATE - INTERVAL '3 months'", True),
    ("fecha BETWEEN now() - INTERVAL '3 months' AND now()", True),
    ("fecha >= date_trunc('month', CURRENT_DATE) - INTERVAL '3 months'", False),
    ("fecha >= DATE '2026-09-01'", False),
])
def test_el_primer_mes_puede_estar_cortado(filtro, cortado):
    p = leer(["mes", "ventas"], MESES, f"SELECT mes, sum(x) AS ventas FROM t WHERE {filtro}")
    assert ("No cuenta setiembre de 2026 ni diciembre de 2026," in p.resumen) is cortado
    assert cifras(p)["Promedio"][0] == ("175" if cortado else "150")


def test_si_baja_un_costo_es_buena_noticia():
    assert leer(["mes", "costo_total"], MESES).tarjetas[1][-1].variacion.buena is True


def test_fechas_de_inicio_de_mes_y_anios():
    filas = [[date(2026, 10, 1), 1], [date(2026, 11, 1), 2], [date(2026, 12, 1), 1]]
    assert cifras(leer(["mes", "ventas"], filas))["Variación"][0] == "100,00 %"
    p = leer(["anio", "ventas"], [[2024, 10], [2025, 20], [2026, 5]])
    assert cifras(p)["Variación"] == ("100,00 %", "2025 contra 2024")


def test_mes_y_categoria_se_suman_por_mes():
    filas = [["2026-10", "A", 1], ["2026-10", "B", 2], ["2026-11", "A", 3], ["2026-11", "B", 3]]
    assert cifras(leer(["mes", "sucursal", "ventas"], filas))["Máximo"] == (
        "6", "noviembre de 2026")


def test_porcentajes_no_se_suman_ni_se_promedian():
    p = leer(["provincia", "porcentaje"], [["A", 30.5], ["B", 20]])
    assert cifras(p) == {"Máximo": ("30,50 %", "A"), "Mínimo": ("20,00 %", "B")}
    serie = leer(["mes", "porcentaje"], [["2026-10", 10], ["2026-11", 12.5]])
    assert cifras(serie)["Variación"][0] == "2,50 p. p."


def test_categorias():
    p = leer(["provincia", "ventas"], [["A", 30], ["B", 15], ["C", 15]])
    assert cifras(p) == {"Total": ("60", "de las 3 filas"), "Promedio": ("20", "por provincia"),
                         "Máximo": ("30", "A"), "Mínimo": ("15", "en 2 casos")}
    assert p.completo


@pytest.mark.parametrize("sql, truncado", [
    (SQL + " ORDER BY b DESC LIMIT 10", False),
    (SQL + " FETCH FIRST 10 ROWS ONLY", False),
    (SQL + " HAVING count(*) > 3", False),
    ("WITH x AS (SELECT a, rank() OVER (ORDER BY b) r FROM t) SELECT a, r FROM x", False),
    (SQL, True),
    ("esto no es ( sql", False),
])
def test_un_top_no_es_el_total(sql, truncado):
    p = leer(["provincia", "ventas"], [["A", 30], ["B", 15]], sql, truncado)
    assert not p.completo
    if truncado:
        # Filas cortadas por el tope y sin la consulta de totales: ninguna cifra
        assert cifras(p) == {}
    else:
        assert cifras(p)["Total"][1] == "de las 2 filas mostradas"


def test_las_cifras_salen_de_los_totales_y_no_de_las_filas():
    """Llegaron 2 de 40 filas: el total, el promedio y los extremos son de las 40."""
    resultado = Resultado(["provincia", "ventas"], [["A", 30], ["B", 15]], True, 1, [False] * 2)
    extra = Complementos(40, {"ventas": Totales(suma=900, promedio=22.5, maximo=30, minimo=2)})
    p = presentar(resultado, "CRC", SQL, "postgres", HOY, extra)
    assert cifras(p) == {"Total": ("900", "de las 40 filas"),
                         "Promedio": ("22,5", "por provincia"),
                         "Máximo": ("30", "A"), "Mínimo": ("2", None)}


@pytest.mark.parametrize("columna, sql", [
    ("precio", SQL), ("ticket_promedio", SQL), ("dias_sin_comprar", SQL),
    ("monto", "SELECT a, avg(b) AS monto FROM t GROUP BY a"),
    ("clientes", "SELECT a, count(DISTINCT b) AS clientes FROM t GROUP BY a"),
    ("ventas", "SELECT a, sum(b) OVER (ORDER BY a) AS ventas FROM t"),
])
def test_lo_que_no_se_suma(columna, sql):
    p = leer(["nombre", columna], [["A", 30], ["B", 15]], sql)
    assert p.sumables == [False, False]
    assert "Total" not in cifras(p)


def test_una_sola_cifra():
    assert cifras(leer(["total_vendido"], [[1250]])) == {"Total vendido": ("₡1 250,00", None)}
    assert cifras(leer(["provincia", "ventas"], [["Limón", 3]])) == {"Ventas": ("3", "Limón")}


def test_un_listado_con_muchas_medidas_no_lleva_tarjetas():
    p = leer(["nombre", "a", "b", "c", "d"], [["x", 1, 2, 3, 4], ["y", 1, 2, 3, 4]])
    assert not any(p.tarjetas)


def test_un_listado_de_facturas_no_lleva_tarjetas():
    filas = [[1, "2026-10-01", 5], [2, "2026-10-01", 6]]
    assert not any(leer(["id", "fecha", "total"], filas).tarjetas)
    columnas = ["fecha", "cliente", "vendedor", "sucursal", "estado", "total"]
    filas = [["2026-10-01", "A", "B", "C", "pagada", 5], ["2026-10-02", "D", "E", "F", "pagada", 6]]
    assert not any(leer(columnas, filas).tarjetas)


def test_top_de_sql_server():
    assert not leer_consulta("SELECT TOP 5 a FROM t", "tsql").completa
    assert leer_consulta("SELECT a FROM t", "tsql").completa
