"""Tarjetas de cifras clave de un resultado. Se calculan acá, sin IA ni consultas nuevas.

La regla es no mostrar una cifra que engañe: no se suman precios, porcentajes ni promedios, y
un período sin terminar no se compara con uno completo.
"""

import re
from calendar import monthrange
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from typing import Any, Literal

from sqlglot import exp, parse_one
from sqlglot.errors import SqlglotError

from app.agent.complementos import Totales

MAX_MEDIDAS = 3

# Palabras del nombre de la columna, sin tildes
PROMEDIOS = {"promedio", "media", "medio", "mediana", "average", "avg", "ticket"}
NO_SUMABLES = PROMEDIOS | {
    "maximo", "maxima", "max", "minimo", "minima", "min", "mayor", "menor", "unitario",
    "acumulado", "acumulada", "saldo", "dias", "edad", "ranking", "posicion"}
# Un precio suelto no se suma; costo_total sí
SUMABLES_CON_TOTAL = {"precio", "precios", "costo", "costos"}
# Que suban no es una buena noticia
MEJOR_SI_BAJA = {"costo", "costos", "gasto", "gastos", "inactivos", "anuladas", "anulados",
                 "devoluciones", "perdida", "perdidas", "deuda", "mora"}


@dataclass(frozen=True)
class Variacion:
    sentido: Literal["up", "down", "flat"]
    buena: bool | None


@dataclass(frozen=True)
class Tarjeta:
    etiqueta: str
    texto: str
    detalle: str | None = None
    variacion: Variacion | None = None
    serie: list[float] = field(default_factory=list)
    valor: float | None = None  # para abreviar la cifra donde no entra


@dataclass(frozen=True)
class Consulta:
    """Lo que dice el SQL sobre su resultado."""

    completa: bool  # sin LIMIT ni HAVING: las filas son todas las partes del total
    no_sumables: frozenset[str]  # columnas que salen de AVG, MAX, COUNT(DISTINCT)…
    # Empieza en un día contado desde hoy («fecha >= hoy - 2 años»), no al inicio de un período
    desde_hoy: bool = False


@dataclass(frozen=True)
class Periodo:
    etiqueta: str
    inicio: date
    fin: date  # sin incluirlo
    completo: bool = True


def leer_consulta(sql: str, dialecto: str | None) -> Consulta:
    try:
        arbol = parse_one(sql, dialect=dialecto) if sql else None
    except SqlglotError:
        arbol = None
    if arbol is None:
        return Consulta(False, frozenset())
    recortes = (exp.Limit, exp.Fetch, exp.Having, exp.RowNumber, exp.Rank, exp.DenseRank)
    no_sumables = {
        columna.alias_or_name.lower() for columna in getattr(arbol, "selects", [])
        if columna.find(exp.Avg, exp.Max, exp.Min, exp.Window)
        or any(conteo.find(exp.Distinct) for conteo in columna.find_all(exp.Count))}
    inicios = [c.expression for c in arbol.find_all(exp.GT, exp.GTE)]
    inicios += [c.args["low"] for c in arbol.find_all(exp.Between)]
    return Consulta(arbol.find(*recortes) is None, frozenset(no_sumables),
                    any(_es_dia_relativo(inicio) for inicio in inicios))


def _es_dia_relativo(limite: exp.Expression) -> bool:
    hoy = (exp.CurrentDate, exp.CurrentTimestamp, exp.CurrentDatetime)
    truncar = (exp.DateTrunc, exp.TimestampTrunc, exp.Extract, exp.Year, exp.Month)
    return limite.find(*hoy) is not None and limite.find(*truncar) is None


def es_sumable(columna: str, palabras: set[str], formato: str, consulta: Consulta) -> bool:
    if formato not in ("money", "integer") or columna.lower() in consulta.no_sumables:
        return False
    if palabras & NO_SUMABLES:
        return False
    return not palabras & SUMABLES_CON_TOTAL or "total" in palabras


# --- Períodos ----------------------------------------------------------------------------


def leer_periodos(
    columna: str, valores: list[Any], nombrar: Callable[[Any], str]
) -> list[Periodo] | None:
    """Un período por fila, o None si la columna no es de fechas."""
    periodos = [_periodo(columna, valor, nombrar) for valor in valores]
    if not periodos or None in periodos:
        return None
    fechas = [v for v in valores if isinstance(v, date)]
    if len(fechas) == len(valores) and len(set(fechas)) > 1 and all(f.day == 1 for f in fechas):
        # date_trunc('month'): cada fecha representa su mes
        return [Periodo(p.etiqueta, p.inicio, _mes_siguiente(p.inicio)) for p in periodos]
    return periodos


def marcar_incompletos(periodos: list[Periodo], desde_hoy: bool, hoy: date) -> list[Periodo]:
    """El período en curso, y el primero si la consulta empieza en un día cualquiera."""
    primero = min((p.inicio for p in periodos), default=None)

    def completo(p: Periodo) -> bool:
        empieza_cortado = (desde_hoy and p.inicio == primero and hoy.day != 1
                           and p.fin - p.inicio > timedelta(days=1))
        return p.fin <= hoy and not empieza_cortado

    return [replace(p, completo=completo(p)) for p in periodos]


def _mes_siguiente(dia: date) -> date:
    return dia.replace(day=1) + timedelta(days=monthrange(dia.year, dia.month)[1])


def _periodo(columna: str, valor: Any, nombrar: Callable[[Any], str]) -> Periodo | None:
    if isinstance(valor, datetime):
        valor = valor.date()
    if isinstance(valor, date):
        return Periodo(nombrar(valor), valor, valor + timedelta(days=1))
    es_anio = re.fullmatch(r"a[nñ]o|anio|year", columna, re.IGNORECASE)
    if isinstance(valor, int) and not isinstance(valor, bool) and es_anio:
        valor = str(valor)
    partes = re.fullmatch(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", valor) if isinstance(
        valor, str) else None
    if not partes:
        return None
    anio, mes, dia = (int(p) if p else None for p in partes.groups())
    try:
        inicio = date(anio, mes or 1, dia or 1)
        fin = (inicio + timedelta(days=1) if dia else _mes_siguiente(inicio) if mes
               else date(anio + 1, 1, 1))
    except (ValueError, OverflowError):
        return None
    return Periodo(nombrar(valor), inicio, fin)


# --- Tarjetas ----------------------------------------------------------------------------


def tarjetas_de_serie(
    datos: list[tuple[Periodo, float]], sumable: bool, palabras: set[str], formato: str,
    texto: Callable[[float, str], str], totales: Totales | None = None,
) -> list[Tarjeta]:
    """Una medida a lo largo del tiempo. Sin sumar, hace falta un solo valor por período."""
    por_periodo: dict[Periodo, float] = {}
    for periodo, valor in datos:
        if periodo in por_periodo and not sumable:
            return []
        por_periodo[periodo] = por_periodo.get(periodo, 0) + valor
    serie = sorted(por_periodo.items(), key=lambda par: par[0].inicio)
    if len(serie) < 2:
        return []
    completos = [par for par in serie if par[0].completo]
    base = completos if len(completos) >= 2 else serie
    valores = [v for _, v in base]
    tarjetas = []
    if sumable:
        # De la consulta de totales, sobre todos los datos; sin ella, de las filas completas
        total = totales.suma if totales and totales.suma is not None else sum(
            v for _, v in serie)
        tarjetas.append(Tarjeta("Total", texto(total, formato),
                                f"{serie[0][0].etiqueta} a {serie[-1][0].etiqueta}",
                                valor=total))
    if formato != "percent" and not palabras & PROMEDIOS:
        tarjetas.append(Tarjeta("Promedio", texto(sum(valores) / len(valores), formato),
                                "por período" if len(base) == len(serie) else "por período completo",
                                valor=sum(valores) / len(valores)))
    mayor = max(base, key=lambda par: par[1])
    tarjetas.append(Tarjeta("Máximo", texto(mayor[1], formato), mayor[0].etiqueta, valor=mayor[1]))
    if not sumable:
        menor = min(base, key=lambda par: par[1])
        tarjetas.append(Tarjeta("Mínimo", texto(menor[1], formato), menor[0].etiqueta, valor=menor[1]))
    variacion = _variacion(base, palabras, formato, texto)
    return [*tarjetas, variacion][:4] if variacion and len(tarjetas) < 4 else tarjetas[:4]


def _variacion(
    serie: list[tuple[Periodo, float]], palabras: set[str], formato: str,
    texto: Callable[[float, str], str],
) -> Tarjeta | None:
    (antes, previo), (ahora, ultimo) = serie[-2:]
    if formato == "percent":
        cifra = texto(abs(ultimo - previo), "percent").removesuffix("%") + "p. p."
    elif previo > 0:
        cifra = texto(abs(ultimo / previo - 1) * 100, "percent")
    else:
        return None  # un cambio sobre cero no tiene porcentaje
    sentido = "flat" if ultimo == previo else "up" if ultimo > previo else "down"
    buena = None if sentido == "flat" else (sentido == "up") != bool(palabras & MEJOR_SI_BAJA)
    return Tarjeta("Variación", cifra, f"{ahora.etiqueta} contra {antes.etiqueta}",
                   Variacion(sentido, buena), [v for _, v in serie[-12:]])


def tarjetas_de_lista(
    datos: list[tuple[str | None, float]], sumable: bool, palabras: set[str], formato: str,
    texto: Callable[[float, str], str], completa: bool, por: str | None,
    totales: Totales | None = None, filas: int | None = None,
) -> list[Tarjeta]:
    """Una medida por categoría o por registro.

    Con totales, las cifras salen de la consulta aparte sobre todos los datos; sin ellos, de las
    filas, que entonces están todas (el llamador no pide tarjetas de filas cortadas).
    """
    valores = [v for _, v in datos]
    filas = filas if filas is not None else len(valores)
    if len(valores) < 2 or filas < 2:
        return []
    suma = totales.suma if totales else sum(valores)
    promedio = totales.promedio if totales else sum(valores) / len(valores)
    cifras = [("Máximo", totales.maximo if totales else max(valores)),
              ("Mínimo", totales.minimo if totales else min(valores))]
    tarjetas = []
    if sumable and suma is not None:
        tarjetas.append(Tarjeta("Total", texto(suma, formato),
                                f"de las {texto(filas, 'integer')} filas" + ("" if completa or totales
                                                           else " mostradas"),
                                valor=suma))
    # El promedio simple de porcentajes o de promedios ignora cuánto pesa cada uno
    if formato != "percent" and not palabras & PROMEDIOS and promedio is not None:
        tarjetas.append(Tarjeta("Promedio", texto(promedio, formato),
                                f"por {por}" if por else "por fila", valor=promedio))
    for etiqueta, limite in cifras:
        if limite is None:
            continue
        iguales = [nombre for nombre, v in datos if v == limite]
        detalle = (iguales[0] if len(iguales) == 1 else f"en {len(iguales)} casos"
                   if iguales else None)
        tarjetas.append(Tarjeta(etiqueta, texto(limite, formato), detalle, valor=limite))
    return tarjetas
