"""Cómo se lee un resultado: formato de cada columna, títulos, cifras clave y una frase.

Todo se calcula acá, sin IA: los datos de las tablas no salen del servidor hacia el modelo.
El navegador repite estos formatos en frontend/lib/format.ts.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

from app.agent.complementos import Complementos, Totales
from app.agent.dashboard import (
    MAX_MEDIDAS, Consulta, Tarjeta, es_sumable, leer_consulta, leer_periodos,
    marcar_incompletos, tarjetas_de_lista, tarjetas_de_serie,
)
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
MAX_TEXTOS = 3
PROVINCIAS = {"san jose": "San José", "alajuela": "Alajuela", "cartago": "Cartago",
              "heredia": "Heredia", "guanacaste": "Guanacaste", "puntarenas": "Puntarenas",
              "limon": "Limón"}
# Los nombres de columna casi nunca llevan tilde
TILDES = {"anio": "año", "anios": "años", "categoria": "categoría", "codigo": "código",
          "credito": "crédito", "descripcion": "descripción", "dia": "día", "dias": "días",
          "maximo": "máximo", "metodo": "método", "minimo": "mínimo", "numero": "número",
          "participacion": "participación", "region": "región", "telefono": "teléfono",
          "ultima": "última", "ultimo": "último", "variacion": "variación"}

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "setiembre",
         "octubre", "noviembre", "diciembre"]
PERIODO = re.compile(r"(\d{4})-(0[1-9]|1[0-2])(?:-(\d{2}))?")


@dataclass(frozen=True)
class Presentacion:
    titulos: list[str]
    formatos: list[Formato]
    simbolo: str | None
    resumen: str
    # Por columna: si sus valores se pueden sumar, y sus cifras clave
    sumables: list[bool]
    tarjetas: list[list[Tarjeta]]
    # Las filas son todas las partes: se puede mostrar cada una como porcentaje del total
    completo: bool


@dataclass(frozen=True)
class Columnas:
    """Qué columnas miden y cuál nombra cada fila, para armar las consultas de complemento."""

    medidas: list[int]
    ejes: list[int]
    sumables: list[bool]
    con_tarjetas: bool  # un resumen por categoría o por período, no una lista de registros
    eje_fecha: int | None


def leer_columnas(resultado: Resultado, sql: str, dialecto: str | None) -> Columnas:
    lectura = _Lectura(resultado, None, leer_consulta(sql, dialecto), date.today())
    return Columnas(lectura.medidas, lectura.ejes, lectura.sumables,
                    lectura.con_tarjetas(), lectura.eje_fecha)


def presentar(
    resultado: Resultado, moneda: str | None, sql: str = "", dialecto: str | None = None,
    hoy: date | None = None, complementos: Complementos | None = None,
) -> Presentacion:
    lectura = _Lectura(resultado, moneda, leer_consulta(sql, dialecto), hoy or date.today(),
                       complementos)
    return Presentacion(lectura.titulos, lectura.formatos, lectura.simbolo, lectura.resumen(),
                        lectura.sumables, lectura.tarjetas(), lectura.completo)


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if not unicodedata.combining(c))


def _palabras(columna: str) -> set[str]:
    return set(re.split(r"[\W_]+", _sin_tildes(columna.lower())))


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
    palabras = _palabras(nombre)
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
    texto = re.sub(r"\w+", lambda p: p[0].upper() if p[0].lower() in SIGLAS
                   else TILDES.get(p[0].lower(), p[0]), texto)
    return texto[:1].upper() + texto[1:]


# --- Lectura del resultado ---------------------------------------------------------------


class _Lectura:
    """Qué columnas miden, cuáles nombran la fila y cuál es la fecha."""

    def __init__(self, resultado: Resultado, moneda: str | None, consulta: Consulta, hoy: date,
                 complementos: Complementos | None = None):
        self.filas, self.truncado = resultado.filas, resultado.truncado
        self.complementos = complementos
        self.columnas = resultado.columnas
        self.simbolo = SIMBOLOS.get(moneda, moneda + ESPACIO) if moneda else None
        self.titulos = [titulo(c) for c in self.columnas]
        self.formatos = [
            clasificar(nombre, [fila[i] for fila in self.filas], con_decimales)
            for i, (nombre, con_decimales)
            in enumerate(zip(self.columnas, resultado.con_decimales, strict=True))]
        self.completo = consulta.completa and not self.truncado
        self.sumables = [es_sumable(c, _palabras(c), f, consulta)
                         for c, f in zip(self.columnas, self.formatos, strict=True)]
        self.medidas = [i for i, f in enumerate(self.formatos) if f not in ("text", "label")]
        self.ejes = [i for i in range(len(self.formatos)) if i not in self.medidas]
        # Los identificadores solo nombran la fila si no hay nada mejor
        self.nombres = [i for i in self.ejes if not self.titulos[i].endswith("ID")] or self.ejes
        fechas = {i: p for i in self.ejes if (p := leer_periodos(
            self.columnas[i], [fila[i] for fila in self.filas], _texto))}
        self.eje_fecha = next(iter(fechas)) if len(fechas) == 1 else None
        self.periodos = marcar_incompletos(fechas.get(self.eje_fecha, []), consulta.desde_hoy, hoy)

    def valor(self, fila: list[Any], i: int) -> str:
        return formatear(fila[i], self.formatos[i], self.simbolo)

    def cifra(self, valor: float, formato: Formato) -> str:
        # El promedio de una cantidad casi nunca es entero
        if formato == "integer" and valor != int(valor):
            formato = "decimal"
        return formatear(valor, formato, self.simbolo)

    def etiqueta(self, fila: list[Any]) -> str | None:
        return ", ".join(self.valor(fila, i) for i in self.nombres[:2]) or None

    def con_tarjetas(self) -> bool:
        # Con identificador y fecha, o muchos datos de texto, cada fila es un registro (una venta
        # con su cliente, vendedor y sucursal) y no un resumen. La misma regla está en chart.ts
        con_id = any(t.endswith("ID") for t in self.titulos)
        textos = [i for i in self.nombres if i != self.eje_fecha]
        registros = (self.eje_fecha is not None and con_id) or len(textos) > MAX_TEXTOS
        return bool(self.filas) and not registros and 0 < len(self.medidas) <= MAX_MEDIDAS

    def tarjetas(self) -> list[list[Tarjeta]]:
        if not self.con_tarjetas():
            return [[] for _ in self.columnas]
        return [self._de_columna(i) if i in self.medidas else [] for i in range(len(self.columnas))]

    def _totales(self, i: int) -> Totales | None:
        if self.complementos is None:
            return None
        return self.complementos.totales.get(self.columnas[i])

    def _de_columna(self, i: int) -> list[Tarjeta]:
        if len(self.filas) == 1:
            return [Tarjeta(self.titulos[i], self.valor(self.filas[0], i),
                            self.etiqueta(self.filas[0]), valor=self.filas[0][i])]
        totales = self._totales(i)
        # Las cifras clave salen de la consulta de totales, sobre todos los datos. Sin ella, de
        # filas cortadas por el tope no se calcula ninguna: serían de una parte.
        if totales is None and self.truncado:
            return []
        comunes = self.sumables[i], _palabras(self.columnas[i]), self.formatos[i], self.cifra
        if self.periodos and not self.truncado:
            serie = tarjetas_de_serie(
                [(p, fila[i]) for p, fila in zip(self.periodos, self.filas, strict=True)
                 if fila[i] is not None], *comunes, totales)
            if serie:
                return serie
        por = self.titulos[self.nombres[0]] if len(self.nombres) == 1 else None
        filas = self.complementos.filas if self.complementos else len(self.filas)
        return tarjetas_de_lista(
            [(self.etiqueta(fila), fila[i]) for fila in self.filas if fila[i] is not None],
            *comunes, self.completo, por[0].lower() + por[1:] if por and por != "Nombre" else None,
            totales, filas)

    # --- Frase -----------------------------------------------------------------------

    def resumen(self) -> str:
        filas, titulos, medidas, ejes = self.filas, self.titulos, self.medidas, self.ejes
        if not filas:
            return "La consulta no devolvió filas."
        if len(filas) == 1:
            [fila] = filas
            if len(medidas) == 1 and len(ejes) == 1 and fila[ejes[0]] is not None:
                [m], [e] = medidas, ejes
                return f"{titulos[m]} de {self.valor(fila, e)}: {self.valor(fila, m)}."
            if len(fila) <= 3:
                return "; ".join(f"{titulos[i]}: {self.valor(fila, i)}"
                                 for i in range(len(fila))) + "."
            return "La consulta devolvió 1 fila."

        cantidad = _numero(len(filas), 0)
        cuantas = (f"La consulta tiene más resultados: estos son los primeros {cantidad}."
                   if self.truncado else f"La consulta devolvió {cantidad} filas.")
        if not medidas or len(medidas) > MAX_MEDIDAS or not 1 <= len(self.nombres) <= 2:
            return cuantas
        m = medidas[0]  # la misma que muestra el gráfico
        etiquetas = [self.etiqueta(fila) for fila in filas]
        if len(set(etiquetas)) != len(etiquetas):
            return cuantas  # el mismo nombre en varias filas: no se sabría de cuál se habla
        datos = [(fila[m], etiqueta) for fila, etiqueta in zip(filas, etiquetas, strict=True)]
        alcance = f" (entre las primeras {cantidad} filas)" if self.truncado else ""
        aviso = ""
        # Un mes a medias siempre parece el peor
        incompletos = list(dict.fromkeys(p.etiqueta for p in self.periodos if not p.completo))
        if incompletos and sum(p.completo for p in self.periodos) >= 2:
            datos = [d for d, p in zip(datos, self.periodos, strict=True) if p.completo]
            aviso = (f" No cuenta {' ni '.join(incompletos)}, con datos incompletos."
                     if len(incompletos) <= 2 else " No cuenta los períodos incompletos.")
        datos = [(v, etiqueta) for v, etiqueta in datos if v is not None]
        if len(datos) < 2:
            return cuantas

        def extremo(limite: float) -> str:
            cifra = self.cifra(limite, self.formatos[m])
            iguales = [etiqueta for v, etiqueta in datos if v == limite]
            if len(iguales) > 2:
                return f"{cifra} (en {_numero(len(iguales), 0)} casos)"
            return f"el de {' y '.join(iguales)} ({cifra})"

        mayor, menor = max(v for v, _ in datos), min(v for v, _ in datos)
        if mayor == menor:
            return (f"{titulos[m]}{alcance}: el mismo valor en todos los casos "
                    f"({self.cifra(mayor, self.formatos[m])}).{aviso}")
        return (f"{titulos[m]}{alcance}: el valor más alto es {extremo(mayor)} "
                f"y el más bajo, {extremo(menor)}.{aviso}")
