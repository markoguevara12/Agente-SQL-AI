"""Flujo del modo consulta: pregunta, SQL, validación, ejecución y auditoría.

Cada intento deja un registro, incluidos los que no llegan a ejecutarse.
"""

import logging
import time
from dataclasses import dataclass

from sqlalchemy import Engine
from sqlalchemy.exc import DBAPIError

from app.agent.llm import ErrorIA
from app.agent.sql_generator import Anterior, PreguntaSinRespuesta, generar_sql
from app.config import get_settings
from app.db.executor import Resultado, ejecutar_consulta
from app.db.schema import describir_esquema, leer_esquema
from app.security.audit import Auditor, ErrorAuditoria, Registro
from app.security.validator import SQLNoPermitido, validar_consulta

logger = logging.getLogger(__name__)

TIEMPO_AGOTADO = "57014"
SIN_PERMISO = "42501"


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


def responder(
    pregunta: str, engine: Engine, auditar: Auditor, anterior: Anterior | None = None
) -> Respuesta:
    """Genera el SQL con la IA y lo ejecuta. Si falla por sintaxis, la IA lo corrige una vez."""
    esquema = describir_esquema(leer_esquema(engine))
    intento_fallido = None
    while True:
        try:
            generado = generar_sql(pregunta, esquema, "PostgreSQL", anterior, intento_fallido)
        except (PreguntaSinRespuesta, ErrorIA) as error:
            estado = "error" if isinstance(error, ErrorIA) else "rechazada"
            auditar(Registro(pregunta, estado, error=str(error)))
            raise
        try:
            return _validar_y_ejecutar(pregunta, generado, engine, auditar)
        except ErrorConsulta as error:
            if not error.detalle_sql:
                raise
            if intento_fallido:
                raise ErrorConsulta("La base rechazó el SQL generado. Probá reformular "
                                    "la pregunta.", error.sql) from error
            intento_fallido = (error.sql, error.detalle_sql)


def ejecutar_editado(
    sql: str, pregunta: str | None, engine: Engine, auditar: Auditor
) -> Respuesta:
    """Corre SQL escrito o editado por el usuario, con los mismos controles que el de la IA."""
    etiqueta = "[SQL manual]" + (f" {pregunta}" if pregunta else "")
    try:
        return _validar_y_ejecutar(etiqueta, sql, engine, auditar)
    except ErrorConsulta as error:
        if not error.detalle_sql:
            raise
        raise ErrorConsulta(f"Error en el SQL: {error.detalle_sql}", error.sql) from error


def _validar_y_ejecutar(
    pregunta: str, sql_original: str, engine: Engine, auditar: Auditor
) -> Respuesta:
    settings = get_settings()
    try:
        sql = validar_consulta(sql_original, [t.nombre for t in leer_esquema(engine)])
    except SQLNoPermitido as error:
        auditar(Registro(pregunta, "rechazada", sql=sql_original, error=str(error)))
        raise

    inicio = time.perf_counter()
    try:
        resultado = ejecutar_consulta(
            engine, sql, settings.query_max_rows, settings.query_timeout_seconds)
    except DBAPIError as error:
        codigo = getattr(error.orig, "sqlstate", None) or ""
        sin_conexion = not codigo or codigo.startswith("08")
        detalle = None if sin_conexion else error.orig.diag.message_primary
        registro = Registro(
            pregunta, "error", sql=sql,
            duracion_ms=round((time.perf_counter() - inicio) * 1000),
            error="Sin conexión con la base" if sin_conexion else f"{codigo}: {detalle}",
        )
        if sin_conexion:
            try:
                auditar(registro)
            except ErrorAuditoria:
                pass  # la misma base está caída: se informa el error original
            raise
        auditar(registro)
        logger.warning("La base rechazó el SQL (SQLSTATE %s)", codigo)
        if codigo == TIEMPO_AGOTADO:
            raise ErrorConsulta(
                f"La consulta superó el máximo de {settings.query_timeout_seconds} segundos.",
                sql) from error
        es_de_sintaxis = codigo.startswith("42") and codigo != SIN_PERMISO
        raise ErrorConsulta("La base no pudo completar la consulta.", sql,
                            detalle if es_de_sintaxis else None) from error

    auditar(Registro(pregunta, "ejecutada", sql=sql, duracion_ms=resultado.duracion_ms,
                     filas=len(resultado.filas)))
    return Respuesta(sql, resultado)
