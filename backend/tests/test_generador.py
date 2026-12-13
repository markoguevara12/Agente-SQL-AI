"""Pruebas del generador de datos, sin base."""

from collections import defaultdict
from datetime import date
from decimal import Decimal

import pytest
from generate import Generador, domingo_de_pascua, es_temporada_alta

FIN = date(2026, 6, 30)


def generar(n_ventas=4000, semilla=7):
    generador = Generador(n_ventas, FIN, semilla, n_clientes=300)
    tablas = {nombre: list(filas) for nombre, filas in generador.dimensiones.items()}
    for lote in generador.lotes_ventas():
        for nombre, filas in lote.items():
            tablas.setdefault(nombre, []).extend(filas)
    return tablas


@pytest.fixture(scope="module")
def datos():
    return generar()


@pytest.mark.parametrize(
    ("anio", "esperado"),
    [(2024, date(2024, 3, 31)), (2025, date(2025, 4, 20)), (2026, date(2026, 4, 5))],
)
def test_pascua(anio, esperado):
    assert domingo_de_pascua(anio) == esperado


def test_temporada_alta():
    assert es_temporada_alta(date(2025, 12, 10))
    assert es_temporada_alta(date(2026, 4, 1))  # Miércoles Santo
    assert not es_temporada_alta(date(2026, 4, 3))  # Viernes Santo
    assert not es_temporada_alta(date(2026, 9, 15))


def test_cantidad_exacta_y_reproducible(datos):
    assert len(datos["ventas"]) == 4000
    assert generar() == datos
    assert generar(semilla=8)["ventas"] != datos["ventas"]


def test_total_coincide_con_el_detalle(datos):
    suma = defaultdict(Decimal)
    for _, venta_id, _, cantidad, precio, descuento in datos["detalle_venta"]:
        suma[venta_id] += Decimal(cantidad * precio) * (100 - descuento) / 100
    for venta in datos["ventas"]:
        assert Decimal(venta[6]) == suma[venta[0]]


def test_pagos_segun_estado(datos):
    pagado = defaultdict(Decimal)
    for _, venta_id, _, monto, fecha in datos["pagos"]:
        pagado[venta_id] += Decimal(monto)
        assert fecha.date() <= FIN
    for venta_id, *_, estado, total in datos["ventas"]:
        if estado == "completada":
            assert pagado[venta_id] == Decimal(total)
        elif estado == "pendiente":
            assert pagado[venta_id] < Decimal(total)
        else:
            assert venta_id not in pagado


def test_fechas_coherentes(datos):
    apertura = {s[0]: s[3] for s in datos["sucursales"]}
    empleados = {e[0]: e for e in datos["empleados"]}
    registro = {c[0]: c[4] for c in datos["clientes"]}
    for _, cliente_id, empleado_id, sucursal_id, fecha, _, _ in datos["ventas"]:
        _, _, puesto, sucursal_empleado, _, _, ingreso = empleados[empleado_id]
        assert puesto == "Vendedor"
        assert sucursal_empleado == sucursal_id
        assert fecha.date() >= max(apertura[sucursal_id], ingreso, registro[cliente_id])
