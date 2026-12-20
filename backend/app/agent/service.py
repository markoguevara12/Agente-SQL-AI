"""Flujo del modo consulta: pregunta, SQL, validación, ejecución y auditoría.

Cada intento deja un registro, incluidos los que no llegan a ejecutarse.
"""

import logging
import time
from dataclasses import dataclass

from sqlalchemy.exc import DBAPIError

from app.agent import complementos as comp
from app.agent.complementos import Complementos
from app.agent.llm import ErrorIA
from app.agent.presentation import leer_columnas
from app.agent.rules import ReglaNoEntendida
from app.agent.seleccion import describir_seleccion, elegir_tablas, mencionadas
from app.agent.sql_generator import (
    Anterior,
    FaltanTablas,
    ParteSQL,
    PreguntaSinRespuesta,
    generar_sql,
)
from app.config import get_settings
from app.db.bases import Base
from app.db.executor import Resultado, ejecutar_consulta
from app.db.motores import clasificar
from app.db.reglas import ReglaNueva, Reglas
from app.db.schema import leer_esquema
from app.security.audit import Auditor, Registro
from app.security.validator import SQLNoPermitido, validar_consulta

logger = logging.getLogger(__name__)

# Lo que puede pasar en lugar de que el modelo devuelva SQL
SIN_SQL = (PreguntaSinRespuesta, ReglaNoEntendida, ErrorIA)


class ErrorConsulta(Exception):
    """El mensaje se le muestra al usuario.

    detalle_sql trae el error de la base solo si es de sintaxis o de nombres. Los demás
    pueden citar datos de las tablas, y no se muestran ni se envían al modelo.
    """

    def __init__(self, mensaje: str, sql: str, detalle_sql: str | None = None):
        super().__init__(mensaje)
        self.sql = sql
        self.detalle_sql = detalle_sql


@dataclass(frozen=True)
class Respuesta:
    sql: str
    resultado: Resultado
    complementos: Complementos | None = None


@dataclass(frozen=True)
class Parte:
    """Una de las consultas de una pregunta de varias partes. Si falló, trae el motivo."""

    titulo: str | None
    sql: str
    resultado: Resultado | None
    error: str | None
    complementos: Complementos | None = None


@dataclass(frozen=True)
class Respuestas:
    partes: list[Parte]


def _generar(
    pregunta: str, base: Base, anterior: Anterior | None = None,
    intento_fallido: tuple[str, str] | None = None, reglas: Reglas = Reglas(),
    nombradas: frozenset[str] = frozenset(),
) -> list[ParteSQL] | ReglaNueva:
    """Le manda al modelo las tablas de la pregunta. Si dice que le falta una que existe en el
    catálogo, reintenta una vez con esa tabla completa.
    """
    tablas = leer_esquema(base)
    if anterior:
        nombradas = nombradas | mencionadas(anterior.sql, tablas)
    texto = f"{anterior.pregunta} {pregunta}" if anterior else pregunta
    elegidas = elegir_tablas(texto, tablas, get_settings().schema_max_tables, set(nombradas))
    for reintento in (False, True):
        esquema = describir_seleccion(tablas, elegidas)
        try:
            return generar_sql(pregunta, esquema, base.motor, anterior, intento_fallido, reglas)
        except FaltanTablas as error:
            faltan = mencionadas(" ".join(error.nombres), tablas) - elegidas
            if not faltan or reintento:
                raise PreguntaSinRespuesta(
                    f"La IA pidió tablas que no encontró en la base: {error}. Probá nombrar "
                    "la tabla en la pregunta.") from error
        except PreguntaSinRespuesta as error:
            # Antes de decir que falta algo, se revisa el catálogo real
            faltan = mencionadas(str(error), tablas) - elegidas
            if not faltan or reintento:
                raise
        logger.info("Reintento con las tablas %s", sorted(faltan))
        elegidas = elegidas | faltan
    raise AssertionError("inalcanzable")


def responder(
    pregunta: str, base: Base, auditar: Auditor, anterior: Anterior | None = None,
    reglas: Reglas = Reglas(),
) -> Respuesta | Respuestas | ReglaNueva:
    """Genera el SQL con la IA y lo ejecuta. Si falla por sintaxis, la IA lo corrige una vez.

    Una pregunta de varias partes puede dar hasta cinco consultas, cada una validada aparte.
    Si el usuario dictó una regla de negocio, la devuelve sin guardarla: falta que la confirme.
    """
    intento_fallido = None
    while True:
        try:
            generado = _generar(pregunta, base, anterior, intento_fallido, reglas)
        except SIN_SQL as error:
            _auditar_sin_sql(pregunta, error, auditar)
            raise
        if isinstance(generado, ReglaNueva):
            auditar(Registro(pregunta, "propuesta"))
            return generado
        if len(generado) > 1 and not intento_fallido:
            return _varias(pregunta, generado, base, auditar, reglas)
        try:
            return _validar_y_ejecutar(pregunta, generado[0].sql, base, auditar)
        except ErrorConsulta as error:
            if not error.detalle_sql:
                raise
            if intento_fallido:
                raise ErrorConsulta("La base rechazó el SQL generado. Probá reformular "
                                    "la pregunta.", error.sql) from error
            intento_fallido = (error.sql, error.detalle_sql)


def generar_sin_ejecutar(
    pregunta: str, base: Base, auditar: Auditor, reglas: Reglas = Reglas()
) -> str:
    """Solo el SQL, ya validado. No toca los datos de la base."""
    try:
        generado = _generar(pregunta, base, reglas=reglas)
        if isinstance(generado, ReglaNueva):
            raise PreguntaSinRespuesta("Eso define una regla de negocio, no es una pregunta. "
                                       "Las reglas se crean y confirman desde la web.")
        if len(generado) > 1:
            titulos = "; ".join(p.titulo or "sin título" for p in generado)
            raise PreguntaSinRespuesta(f"Esa pregunta necesita {len(generado)} consultas "
                                       f"({titulos}). Pedilas de a una.")
    except SIN_SQL as error:
        _auditar_sin_sql(pregunta, error, auditar)
        raise
    sql = _validar(pregunta, generado[0].sql, base, auditar)
    auditar(Registro(pregunta, "propuesta", sql=sql))
    return sql


def ejecutar_editado(
    sql: str, pregunta: str | None, base: Base, auditar: Auditor, complementar: bool = True
) -> Respuesta:
    """Corre SQL escrito o editado por el usuario, con los mismos controles que el de la IA.

    complementar: suma las consultas de totales y del gráfico. MCP no las usa.
    """
    etiqueta = "[SQL manual]" + (f" {pregunta}" if pregunta else "")
    try:
        return _validar_y_ejecutar(etiqueta, sql, base, auditar, complementar)
    except ErrorConsulta as error:
        if not error.detalle_sql:
            raise
        raise ErrorConsulta(f"Error en el SQL: {error.detalle_sql}", error.sql) from error


def ejecutar_guardado(
    partes: list[ParteSQL], pregunta: str, base: Base, auditar: Auditor
) -> Respuesta | Respuestas:
    """Una pregunta de ejemplo con su SQL guardado: no llama a la IA, ni para corregir, pero
    cada parte pasa por security/ y queda auditada."""
    if len(partes) == 1:
        return _validar_y_ejecutar(pregunta, partes[0].sql, base, auditar)
    return _varias(pregunta, partes, base, auditar, Reglas(), corregir=False)


def generar_partes(
    pregunta: str, base: Base, auditar: Auditor, reglas: Reglas = Reglas()
) -> list[ParteSQL]:
    """Las consultas de la pregunta, una o varias, ya validadas, sin ejecutarlas."""
    try:
        generado = _generar(pregunta, base, reglas=reglas)
        if isinstance(generado, ReglaNueva):
            raise PreguntaSinRespuesta("Eso define una regla de negocio, no es una pregunta.")
    except SIN_SQL as error:
        _auditar_sin_sql(pregunta, error, auditar)
        raise
    return [ParteSQL(p.titulo, _validar(pregunta, p.sql, base, auditar)) for p in generado]


def _varias(
    pregunta: str, partes: list[ParteSQL], base: Base, auditar: Auditor, reglas: Reglas,
    corregir: bool = True,
) -> Respuestas:
    """Primero se validan todas: si una no pasa la seguridad, no se ejecuta ninguna.

    corregir: si la base rechaza una parte, la IA la corrige una vez.
    """
    etiquetas = [f"{pregunta} (parte {i} de {len(partes)}" + (f": {p.titulo})" if p.titulo
                                                               else ")")
                 for i, p in enumerate(partes, 1)]
    validadas = [_validar(etiqueta, p.sql, base, auditar)
                 for etiqueta, p in zip(etiquetas, partes, strict=True)]
    resultado = []
    for etiqueta, parte, sql in zip(etiquetas, partes, validadas, strict=True):
        try:
            respuesta = _validar_y_ejecutar(etiqueta, sql, base, auditar)
        except ErrorConsulta as error:
            if not error.detalle_sql or not corregir:
                resultado.append(Parte(parte.titulo, error.sql, None, str(error)))
                continue
            try:
                respuesta = _corregir(pregunta, etiqueta, parte, error, base, auditar, reglas)
            except (ErrorConsulta, SQLNoPermitido, *SIN_SQL) as otro:
                resultado.append(Parte(parte.titulo, getattr(otro, "sql", sql), None, str(otro)))
                continue
        resultado.append(Parte(parte.titulo, respuesta.sql, respuesta.resultado, None,
                               respuesta.complementos))
    return Respuestas(resultado)


def _corregir(
    pregunta: str, etiqueta: str, parte: ParteSQL, error: ErrorConsulta, base: Base,
    auditar: Auditor, reglas: Reglas,
) -> Respuesta:
    """La IA corrige una sola parte, una vez, con el error de la base."""
    sola = f"{pregunta}\nResolvé solo esta parte: {parte.titulo}" if parte.titulo else pregunta
    corregido = _generar(sola, base, intento_fallido=(error.sql, error.detalle_sql or ""),
                         reglas=reglas,
                         nombradas=frozenset(mencionadas(error.sql, leer_esquema(base))))
    if isinstance(corregido, ReglaNueva):
        raise PreguntaSinRespuesta("La IA no pudo corregir esta parte.")
    try:
        return _validar_y_ejecutar(etiqueta, corregido[0].sql, base, auditar)
    except ErrorConsulta as otro:
        raise ErrorConsulta("La base rechazó el SQL de esta parte.", otro.sql) from otro


def _auditar_sin_sql(pregunta: str, error: Exception, auditar: Auditor) -> None:
    estado = "error" if isinstance(error, ErrorIA) else "rechazada"
    auditar(Registro(pregunta, estado, error=str(error)))


def _validar(pregunta: str, sql: str, base: Base, auditar: Auditor) -> str:
    try:
        return validar_consulta(sql, [t.nombre for t in leer_esquema(base)],
                                base.motor.dialecto, base.esquemas)
    except SQLNoPermitido as error:
        auditar(Registro(pregunta, "rechazada", sql=sql, error=str(error)))
        raise


def _validar_y_ejecutar(
    pregunta: str, sql_original: str, base: Base, auditar: Auditor, complementar: bool = True
) -> Respuesta:
    sql = _validar(pregunta, sql_original, base, auditar)
    inicio = time.perf_counter()
    try:
        resultado = ejecutar_consulta(base, sql)
    except DBAPIError as error:
        fallo = clasificar(base.perfil.motor, error)
        sin_conexion = fallo.tipo == "conexion"
        registro = Registro(
            pregunta, "error", sql=sql,
            duracion_ms=round((time.perf_counter() - inicio) * 1000),
            error="Sin conexión con la base" if sin_conexion
            else f"{fallo.codigo}: {fallo.detalle}",
        )
        auditar(registro)
        if sin_conexion:
            raise
        logger.warning("La base rechazó el SQL (%s)", fallo.codigo)
        if fallo.tipo == "tiempo":
            raise ErrorConsulta(
                f"La consulta superó el máximo de {base.max_segundos} segundos.", sql) from error
        raise ErrorConsulta("La base no pudo completar la consulta.", sql,
                            fallo.detalle if fallo.tipo == "sintaxis" else None) from error

    auditar(Registro(pregunta, "ejecutada", sql=sql, duracion_ms=resultado.duracion_ms,
                     filas=len(resultado.filas)))
    extra = _complementar(pregunta, sql, resultado, base, auditar) if complementar else None
    return Respuesta(sql, resultado, extra)


def _complementar(
    pregunta: str, sql: str, resultado: Resultado, base: Base, auditar: Auditor
) -> Complementos | None:
    """Totales sobre todos los datos y, con muchas categorías, el gráfico con «Otros».

    Si una falla, la respuesta sigue: sin totales no se muestran cifras de filas cortadas.
    """
    if len(resultado.filas) < 2:
        return None
    dialecto = base.motor.dialecto
    columnas = leer_columnas(resultado, sql, dialecto)
    if not columnas.con_tarjetas:
        return None
    medidas = [resultado.columnas[i] for i in columnas.medidas]
    fila = _extra(f"{pregunta} (totales)", comp.sql_de_totales(sql, dialecto, medidas),
                  base, auditar)
    if fila is None:
        return None
    filas, totales = comp.leer_totales(medidas, fila.filas[0])
    extra = Complementos(filas, totales)
    una_categoria = len(columnas.ejes) == 1 and columnas.eje_fecha is None
    if una_categoria and filas > comp.MAX_CATEGORIAS:
        grafico = _extra(f"{pregunta} (gráfico)", comp.sql_de_grafico(
            sql, dialecto, resultado.columnas, columnas.ejes[0], columnas.medidas,
            columnas.sumables), base, auditar)
        if grafico is not None:
            extra = Complementos(filas, totales, grafico.columnas, grafico.filas,
                                 otros=any(f[columnas.ejes[0]] == comp.OTROS
                                           for f in grafico.filas))
    return extra


def _extra(pregunta: str, sql: str, base: Base, auditar: Auditor) -> Resultado | None:
    """Una consulta de complemento: pasa por security/, se ejecuta y se audita como las demás."""
    try:
        return _validar_y_ejecutar(pregunta, sql, base, auditar, complementar=False).resultado
    except (SQLNoPermitido, ErrorConsulta) as error:
        logger.warning("Sin complemento (%s): %s", type(error).__name__, error)
        return None
