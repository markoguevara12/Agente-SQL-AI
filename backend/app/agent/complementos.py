"""Consultas que acompañan a un resultado de varias filas, armadas desde su SQL ya validado.

- Totales: SUM, AVG, MAX, MIN y COUNT sobre el resultado completo. Las cifras clave salen de
  acá y nunca de sumar las filas que llegaron, que pueden estar cortadas por el tope.
- Gráfico: con muchas categorías, las más grandes y el resto sumado en «Otros», agrupado por
  la base y no por el navegador.

Cada una vuelve a pasar por security/ antes de ejecutarse.
"""

import re
from dataclasses import dataclass

from sqlglot import exp, parse_one

TOP_GRAFICO = 15
MAX_CATEGORIAS = 20  # con más que esto, el gráfico junta el resto en «Otros»
OTROS = "Otros"
POSICION = "posicion_grafico"


@dataclass(frozen=True)
class Totales:
    """Una medida sobre todas las filas del resultado."""

    suma: float | None
    promedio: float | None
    maximo: float | None
    minimo: float | None


@dataclass(frozen=True)
class Complementos:
    filas: int  # filas del resultado completo, sin el tope
    totales: dict[str, Totales]  # por nombre de columna
    grafico_columnas: list[str] | None = None
    grafico_filas: list[list] | None = None
    otros: bool = False  # el gráfico junta el resto en «Otros»


def _simple(nombre: str) -> bool:
    # Sin comillas, cada motor la busca sin distinguir mayúsculas (Oracle las pasa a mayúsculas)
    return re.fullmatch(r"[a-z_][a-z0-9_]*", nombre) is not None


def _columna(nombre: str) -> exp.Column:
    return exp.column(nombre, quoted=not _simple(nombre))


def _base(sql: str, dialecto: str) -> exp.Subquery:
    """El SQL como subconsulta. Sin LIMIT, el ORDER BY sobra (y SQL Server no lo acepta)."""
    arbol = parse_one(sql, dialect=dialecto)
    if not any(arbol.args.get(k) for k in ("limit", "offset", "fetch")):
        arbol.set("order", None)
    return arbol.subquery("q")


def _real(columna: exp.Expression) -> exp.Expression:
    # AVG de enteros da un entero en SQL Server
    return exp.cast(columna, exp.DataType.build("DOUBLE"))


def sql_de_totales(sql: str, dialecto: str, medidas: list[str]) -> str:
    selects: list[exp.Expression] = [exp.alias_(exp.Count(this=exp.Star()), "filas")]
    for i, nombre in enumerate(medidas):
        columna = _columna(nombre)
        selects += [
            exp.alias_(exp.Sum(this=columna.copy()), f"suma_{i}"),
            exp.alias_(exp.Avg(this=_real(columna.copy())), f"promedio_{i}"),
            exp.alias_(exp.Max(this=columna.copy()), f"maximo_{i}"),
            exp.alias_(exp.Min(this=columna.copy()), f"minimo_{i}"),
        ]
    return exp.select(*selects).from_(_base(sql, dialecto)).sql(dialect=dialecto)


def leer_totales(medidas: list[str], fila: list) -> tuple[int, dict[str, Totales]]:
    numero = lambda v: None if v is None else float(v)  # noqa: E731
    totales = {
        nombre: Totales(*(numero(v) for v in fila[1 + 4 * i: 5 + 4 * i]))
        for i, nombre in enumerate(medidas)}
    return int(fila[0]), totales


def sql_de_grafico(
    sql: str, dialecto: str, columnas: list[str], categoria: int, medidas: list[int],
    sumables: list[bool],
) -> str:
    """Las TOP_GRAFICO más grandes por la primera medida, y el resto en una fila «Otros».

    Solo se suman en «Otros» las medidas que se pueden sumar; las demás quedan vacías ahí.
    """
    primera = _columna(columnas[medidas[0]])
    orden = exp.Order(expressions=[exp.Ordered(this=primera, desc=True, nulls_first=False)])
    posicion = exp.Window(this=exp.RowNumber(), order=orden)
    interna = exp.select(exp.Column(this=exp.Star(), table=exp.to_identifier("q")),
                         exp.alias_(posicion, POSICION)).from_(_base(sql, dialecto))
    en_top = exp.LTE(this=exp.column(POSICION), expression=exp.Literal.number(TOP_GRAFICO))
    nombre = exp.Case(ifs=[exp.If(this=en_top, true=exp.cast(
        _columna(columnas[categoria]), exp.DataType.build("VARCHAR(200)")))],
        default=exp.Literal.string(OTROS))
    selects: list[exp.Expression] = []
    for i, columna in enumerate(columnas):
        if i == categoria:
            selects.append(exp.alias_(nombre.copy(), columna, quoted=not _simple(columna)))
        elif i in medidas:
            valor = _columna(columna)
            if not sumables[i]:
                valor = exp.Case(ifs=[exp.If(this=en_top.copy(), true=valor)])
            agregada = exp.Sum(this=valor) if sumables[i] else exp.Max(this=valor)
            selects.append(exp.alias_(agregada, columna, quoted=not _simple(columna)))
    consulta = (exp.select(*selects).from_(interna.subquery("r"))
                .group_by(nombre.copy())
                .order_by(exp.Min(this=exp.column(POSICION))))
    return consulta.sql(dialect=dialecto)
