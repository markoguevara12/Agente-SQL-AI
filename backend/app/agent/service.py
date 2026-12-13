"""Flujo del modo consulta: pregunta, SQL, validación, ejecución y auditoría."""

import logging
import time
from dataclasses import dataclass

from sqlalchemy import Engine
from sqlalchemy.exc import DBAPIError

from app.agent.llm import ErrorIA
from app.agent.sql_generator import PreguntaSinRespuesta, generar_sql
from app.config import get_settings
from app.db.executor import Resultado, ejecutar_consulta
from app.db.schema import describir_esquema, leer_esquema
from app.security.audit import Auditor, ErrorAuditoria, Registro
from app.security.validator import SQLNoPermitido, validar_consulta

logger = logging.getLogger(__name__)

TIEMPO_AGOTADO = "57014"
SIN_PERMISO = "42501"


class ErrorConsulta(Exception):
    """El mensaje se le muestra al usuario."""

    def __init__(self, mensaje: str, sql: str):
        super().__init__(mensaje)
        self.sql = sql


@dataclass(frozen=True)
class Respuesta:
    sql: str
    resultado: Resultado


def responder(pregunta: str, engine: Engine, auditar: Auditor) -> Respuesta:
    """Cada intento deja un registro, incluidos los que no llegan a ejecutarse."""
    settings = get_settings()
    tablas = leer_esquema(engine)
    nombres = [t.nombre for t in tablas]
    esquema = describir_esquema(tablas)
    intento_fallido = None
    while True:
        generado = None
        try:
            generado = generar_sql(pregunta, esquema, "PostgreSQL", intento_fallido)
            sql = validar_consulta(generado, nombres)
        except (PreguntaSinRespuesta, SQLNoPermitido) as error:
            auditar(Registro(pregunta, "rechazada", sql=generado, error=str(error)))
            raise
        except ErrorIA as error:
            auditar(Registro(pregunta, "error", error=str(error)))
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
            logger.warning("La base rechazó el SQL generado (SQLSTATE %s)", codigo)
            if codigo == TIEMPO_AGOTADO:
                raise ErrorConsulta(
                    f"La consulta superó el máximo de {settings.query_timeout_seconds} segundos.",
                    sql) from error
            # Clase 42: sintaxis o nombres. Son los únicos errores que vuelven al modelo,
            # porque los demás pueden citar datos de las tablas.
            if intento_fallido or not codigo.startswith("42") or codigo == SIN_PERMISO:
                raise ErrorConsulta("La base rechazó el SQL generado. Probá reformular "
                                    "la pregunta.", sql) from error
            intento_fallido = (sql, detalle or codigo)
        else:
            auditar(Registro(pregunta, "ejecutada", sql=sql, duracion_ms=resultado.duracion_ms,
                             filas=len(resultado.filas)))
            return Respuesta(sql, resultado)
