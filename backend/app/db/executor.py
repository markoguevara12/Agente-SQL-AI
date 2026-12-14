"""Ejecución de consultas ya validadas, con límite de tiempo y de filas."""

import time
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.db.bases import Base


@dataclass(frozen=True)
class Resultado:
    columnas: list[str]
    filas: list[list[Any]]
    truncado: bool
    duracion_ms: int
    # Por columna: si el tipo de la base tiene decimales. Al pasar a JSON, 100.00 queda en 100
    con_decimales: list[bool]


def _a_json(valor: Any) -> Any:
    if valor is None or isinstance(valor, (bool, int, float, str, date, datetime)):
        return valor
    if isinstance(valor, Decimal):
        if not valor.is_finite():
            return str(valor)
        return int(valor) if valor == valor.to_integral_value() else float(valor)
    return str(valor)


def _tiene_decimales(valor: Any) -> bool:
    if isinstance(valor, Decimal):
        return valor.is_finite() and valor.as_tuple().exponent < 0
    return isinstance(valor, float)


def ejecutar_consulta(
    base: Base, sql: str, max_filas: int | None = None, max_segundos: int | None = None
) -> Resultado:
    """Sin límites explícitos, usa los del perfil."""
    max_filas = max_filas or base.max_filas
    inicio = time.perf_counter()
    with base.engine.connect() as conn:
        base.motor.limitar(conn, max_segundos or base.max_segundos)
        # stream_results usa un cursor del servidor: no trae a memoria más que el tope.
        # no_parameters evita que un % dentro de un LIKE se tome como parámetro.
        cursor = conn.execution_options(
            stream_results=True, max_row_buffer=max_filas + 1, no_parameters=True
        ).exec_driver_sql(sql)
        columnas = list(cursor.keys())
        filas = cursor.fetchmany(max_filas + 1)
        cursor.close()
    return Resultado(
        columnas=columnas,
        filas=[[_a_json(v) for v in fila] for fila in filas[:max_filas]],
        truncado=len(filas) > max_filas,
        duracion_ms=round((time.perf_counter() - inicio) * 1000),
        con_decimales=[any(_tiene_decimales(fila[i]) for fila in filas)
                       for i in range(len(columnas))],
    )
