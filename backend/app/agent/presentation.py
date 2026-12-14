"""Cómo se lee un resultado: formato de cada columna, títulos y una frase que lo resume.

Todo se calcula acá, sin IA: los datos de las tablas no salen del servidor hacia el modelo.
El navegador repite estos formatos en frontend/lib/format.ts.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

from app.db.executor import Resultado

Formato = Literal["text", "label", "percent", "money", "integer", "decimal"]

SIMBOLOS = {"CRC": "₡", "USD": "$", "EUR": "€"}
ESPACIO = " "  # el número y su signo no se separan al cortar la línea

# Palabras del nombre de la columna, sin tildes
PORCENTAJE = {"porcentaje", "porcentual", "pct", "porc", "percent", "percentage"}
CANTIDAD = {"cantidad", "cantidades", "conteo", "count", "numero", "num", "unidades",
            "existencias", "stock", "dias", "veces"}
DINERO = {"monto", "montos", "precio", "precios", "costo", "costos", "importe", "salario",
          "salarios", "subtotal", "ticket", "saldo", "margen", "ganancia", "utilidad",
          "ingresos", "facturado", "facturacion", "vendido", "recaudado", "gasto", "gastos",
          "pagado"}
# Pueden ser un monto o un conteo: decide el tipo
DUDOSAS = {"total", "totales", "venta", "ventas", "pago", "pagos", "valor", "compras"}

SIGLAS = {"sinpe", "id", "iva", "sql"}
PROVINCIAS = {"san jose": "San José", "alajuela": "Alajuela", "cartago": "Cartago",
              "heredia": "Heredia", "guanacaste": "Guanacaste", "puntarenas": "Puntarenas",
              "limon": "Limón"}

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "setiembre",
         "octubre", "noviembre", "diciembre"]
PERIODO = re.compile(r"(\d{4})-(0[1-9]|1[0-2])(?:-(\d{2}))?")


@dataclass(frozen=True)
class Presentacion:
    titulos: list[str]
    formatos: list[Formato]
    simbolo: str | None
    resumen: str


def presentar(resultado: Resultado, moneda: str | None) -> Presentacion:
    simbolo = SIMBOLOS.get(moneda, moneda + ESPACIO) if moneda else None
    titulos = [titulo(c) for c in resultado.columnas]
    formatos = [clasificar(nombre, [fila[i] for fila in resultado.filas], con_decimales)
                for i, (nombre, con_decimales)
                in enumerate(zip(resultado.columnas, resultado.con_decimales, strict=True))]
    return Presentacion(titulos, formatos, simbolo,
                        _resumir(resultado, titulos, formatos, simbolo))


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if not unicodedata.combining(c))


# --- Formato de cada columna -------------------------------------------------------------


def clasificar(columna: str, valores: list[Any], con_decimales: bool) -> Formato:
    """con_decimales: el tipo de la base tiene decimales, aunque los valores sean redondos."""
    numeros = [v for v in valores if v is not None]
    if not numeros or any(isinstance(v, bool) or not isinstance(v, (int, float))
                          for v in numeros):
        return "text"
    nombre = columna.lower()
    if re.fullmatch(r"id|.+_id|a[nñ]o|anio|year", nombre):
        return "label"
    palabras = set(re.split(r"[\W_]+", _sin_tildes(nombre)))
    enteros = all(v == int(v) for v in numeros)
    if palabras & PORCENTAJE:
        return "percent"
    if palabras & CANTIDAD:
        return "integer" if enteros else "decimal"
    if palabras & DINERO or (palabras & DUDOSAS and con_decimales):
        return "money"
    return "integer" if enteros else "decimal"


def formatear(valor: Any, formato: Formato, simbolo: str | None = None) -> str:
    if valor is None:
        return "sin dato"
    if isinstance(valor, bool):
        return "Sí" if valor else "No"
    if formato == "label" or not isinstance(valor, (int, float)):
        return _texto(valor)
    if formato == "integer":
        return _numero(valor, 0)
    if formato == "decimal":
        texto = _numero(valor, 2)
        return texto.rstrip("0").rstrip(",")
    if formato == "percent":
        return _numero(valor, 2) + ESPACIO + "%"
    signo = "-" if valor < 0 else ""
    return signo + (simbolo or "") + _numero(abs(valor), 2)


def _numero(valor: float, decimales: int) -> str:
    redondo = Decimal(str(valor)).quantize(Decimal(1).scaleb(-decimales), ROUND_HALF_UP)
    return f"{redondo:,}".replace(",", ESPACIO).replace(".", ",")


def _texto(valor: Any) -> str:
    if isinstance(valor, datetime) and (valor.hour or valor.minute or valor.second):
        return f"{_texto(valor.date())}, {valor:%H:%M}"
    if isinstance(valor, date):
        return f"{valor.day} de {MESES[valor.month - 1]} de {valor.year}"
    texto = " ".join(str(valor).split())
    if periodo := PERIODO.fullmatch(texto):
        anio, mes, dia = periodo.groups()
        return (f"{int(dia)} de " if dia else "") + f"{MESES[int(mes) - 1]} de {anio}"
    return texto if len(texto) <= 60 else texto[:59] + "…"


# --- Títulos -----------------------------------------------------------------------------


def titulo(columna: str) -> str:
    """porcentaje_sinpe → Porcentaje SINPE; ventas_san_jose → Ventas San José."""
    texto = " ".join(columna.replace("_", " ").split())
    if texto.isupper():
        texto = texto.lower()  # hay motores que devuelven los nombres en mayúsculas
    for provincia, nombre in PROVINCIAS.items():
        # La tilde puede estar o no: san jose, san josé
        patron = provincia.replace("jose", "jos[eé]").replace("limon", "lim[oó]n")
        texto = re.sub(rf"\b{patron}\b", nombre, texto, flags=re.IGNORECASE)
    texto = re.sub(r"\w+", lambda p: p[0].upper() if p[0].lower() in SIGLAS else p[0], texto)
    return texto[:1].upper() + texto[1:]


# --- Frase -------------------------------------------------------------------------------


def _resumir(resultado: Resultado, titulos: list[str], formatos: list[Formato],
             simbolo: str | None) -> str:
    filas = resultado.filas
    if not filas:
        return "La consulta no devolvió filas."
    medidas = [i for i, f in enumerate(formatos) if f not in ("text", "label")]
    ejes = [i for i in range(len(formatos)) if i not in medidas]

    def valor(fila: list[Any], i: int) -> str:
        return formatear(fila[i], formatos[i], simbolo)

    if len(filas) == 1:
        [fila] = filas
        if len(medidas) == 1 and len(ejes) == 1 and fila[ejes[0]] is not None:
            [m], [e] = medidas, ejes
            return f"{titulos[m]} de {valor(fila, e)}: {valor(fila, m)}."
        if len(fila) <= 3:
            return "; ".join(f"{titulos[i]}: {valor(fila, i)}" for i in range(len(fila))) + "."
        return "La consulta devolvió 1 fila."

    cuantas = (f"La consulta tiene más resultados: estos son los primeros {_numero(len(filas), 0)}."
               if resultado.truncado else f"La consulta devolvió {_numero(len(filas), 0)} filas.")
    # Los identificadores solo nombran la fila si no hay nada mejor
    nombres = [i for i in ejes if not titulos[i].endswith("ID")] or ejes
    if not medidas or len(medidas) > 3 or not 1 <= len(nombres) <= 2:
        return cuantas
    m = medidas[0]  # la misma que muestra el gráfico
    etiquetas = [", ".join(valor(fila, i) for i in nombres) for fila in filas]
    if len(set(etiquetas)) != len(etiquetas):
        return cuantas  # el mismo nombre en varias filas: no se sabría de cuál se habla
    con_dato = [(fila[m], etiqueta) for fila, etiqueta in zip(filas, etiquetas, strict=True)
                if fila[m] is not None]
    if len(con_dato) < 2:
        return cuantas

    def extremo(limite: float) -> str:
        cifra = formatear(limite, formatos[m], simbolo)
        iguales = [etiqueta for v, etiqueta in con_dato if v == limite]
        if len(iguales) > 2:
            return f"{cifra} (en {_numero(len(iguales), 0)} casos)"
        return f"el de {' y '.join(iguales)} ({cifra})"

    alcance = f" (entre las primeras {_numero(len(filas), 0)} filas)" if resultado.truncado else ""
    mayor, menor = max(v for v, _ in con_dato), min(v for v, _ in con_dato)
    if mayor == menor:
        return (f"{titulos[m]}{alcance}: el mismo valor en todos los casos "
                f"({formatear(mayor, formatos[m], simbolo)}).")
    return (f"{titulos[m]}{alcance}: el valor más alto es {extremo(mayor)} "
            f"y el más bajo, {extremo(menor)}.")
