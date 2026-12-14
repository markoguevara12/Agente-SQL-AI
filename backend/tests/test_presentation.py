"""Formato, títulos y frase de un resultado. No usan la base ni la IA."""

from datetime import datetime

import pytest

from app.agent.presentation import clasificar, formatear, presentar, titulo
from app.db.executor import Resultado


def resumen(columnas, filas, con_decimales=None, truncado=False, moneda="CRC"):
    resultado = Resultado(columnas, filas, truncado, 1, con_decimales or [False] * len(columnas))
    return presentar(resultado, moneda).resumen.replace(" ", " ")


@pytest.mark.parametrize("columna, valores, con_decimales, formato", [
    ("porcentaje_sinpe", [30.07, 28.9], True, "percent"),
    ("precio", [1250], True, "money"),
    ("total_vendido", [1250300], False, "money"),
    ("total", [1250300], True, "money"),  # sum(numeric): redondo, pero es dinero
    ("total_ventas", [161498], False, "integer"),  # count(*)
    ("cantidad_vendida", [12], False, "integer"),
    ("cantidad_promedio", [2.5], True, "decimal"),
    ("días_sin_comprar", [95], False, "integer"),
    ("cliente_id", [7], False, "label"),
    ("año", [2026], False, "label"),
    ("precio", [None], False, "text"),
    ("activo", [True], False, "text"),
])
def test_formato_por_nombre_y_tipo(columna, valores, con_decimales, formato):
    assert clasificar(columna, valores, con_decimales) == formato


@pytest.mark.parametrize("valor, formato, texto", [
    (28.9, "percent", "28,90 %"),
    (1250300, "money", "₡1 250 300,00"),
    (-5.5, "money", "-₡5,50"),
    (1250, "integer", "1 250"),
    (2.5, "decimal", "2,5"),
    (100.0, "decimal", "100"),
    (2.675, "percent", "2,68 %"),
])
def test_numeros(valor, formato, texto):
    assert formatear(valor, formato, "₡").replace(" ", " ") == texto


def test_sin_moneda_no_se_inventa_el_simbolo():
    assert resumen(["monto"], [[10.5]], moneda=None) == "Monto: 10,50."
    assert resumen(["monto"], [[10.5]], moneda="USD") == "Monto: $10,50."


@pytest.mark.parametrize("columna, esperado", [
    ("porcentaje_sinpe", "Porcentaje SINPE"),
    ("ventas_san_jose", "Ventas San José"),
    ("total_limon", "Total Limón"),
    ("cliente_id", "Cliente ID"),
    ("IVA_TOTAL", "IVA total"),
    ("Ventas de Heredia", "Ventas de Heredia"),
    ("idioma", "Idioma"),
])
def test_titulos(columna, esperado):
    assert titulo(columna) == esperado


def test_frase_con_el_mayor_y_el_menor():
    assert resumen(["provincia", "porcentaje_sinpe"],
                   [["Heredia", 30.07], ["Cartago", 28.9], ["Limón", 19.93]]) == (
        "Porcentaje SINPE: el valor más alto es el de Heredia (30,07 %) "
        "y el más bajo, el de Limón (19,93 %).")


def test_frase_de_una_fila():
    assert resumen(["total_vendido"], [[1250300]]) == "Total vendido: ₡1 250 300,00."
    assert resumen(["total_vendido"], [[None]]) == "Total vendido: sin dato."
    assert resumen(["provincia", "ventas"], [["Limón", 39000]]) == "Ventas de Limón: 39 000."


def test_frase_por_mes_y_por_dia():
    assert "enero de 2026 (3) y el más bajo, el de setiembre de 2025 (1)" in resumen(
        ["mes", "ventas"], [["2025-09", 1], ["2025-12", 2], ["2026-01", 3]])
    assert "el de 2 de enero de 2026 (3)" in resumen(
        ["dia", "ventas"], [[datetime(2026, 1, 1), 1], [datetime(2026, 1, 2), 3]])


def test_frase_con_empates_vacios_y_recorte():
    assert "el de A y B (9) y el más bajo, 1 (en 3 casos)" in resumen(
        ["sucursal", "ventas"], [["A", 9], ["B", 9], ["C", 1], ["D", 1], ["E", 1], ["F", None]])
    assert "el mismo valor en todos los casos (9)" in resumen(
        ["sucursal", "ventas"], [["A", 9], ["B", 9]])
    assert "(entre las primeras 2 filas)" in resumen(
        ["sucursal", "ventas"], [["A", 9], ["B", 1]], truncado=True)


@pytest.mark.parametrize("columnas, filas", [
    (["nombre"], [["A"], ["B"]]),  # sin medida
    (["ventas"], [[1], [2]]),  # sin nombre para cada fila
    (["cliente", "ventas"], [["Ana", 1], ["Ana", 2]]),  # nombres repetidos
])
def test_sin_una_medida_clara_dice_cuantas_filas(columnas, filas):
    assert resumen(columnas, filas) == "La consulta devolvió 2 filas."


def test_sin_filas():
    assert resumen(["a"], []) == "La consulta no devolvió filas."
