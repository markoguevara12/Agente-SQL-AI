"""Flujo del modo consulta: pregunta, SQL, validación y ejecución."""

import logging
from dataclasses import dataclass

from sqlalchemy import Engine
from sqlalchemy.exc import DBAPIError

from app.agent.sql_generator import generar_sql
from app.config import get_settings
from app.db.executor import Resultado, ejecutar_consulta
from app.db.schema import describir_esquema, leer_esquema
from app.security.validator import validar_consulta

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


def responder(pregunta: str, engine: Engine) -> Respuesta:
    settings = get_settings()
    esquema = describir_esquema(leer_esquema(engine))
    intento_fallido = None
    while True:
        sql = validar_consulta(generar_sql(pregunta, esquema, "PostgreSQL", intento_fallido))
        try:
            resultado = ejecutar_consulta(
                engine, sql, settings.query_max_rows, settings.query_timeout_seconds)
            return Respuesta(sql, resultado)
        except DBAPIError as error:
            codigo = getattr(error.orig, "sqlstate", None) or ""
            if not codigo or codigo.startswith("08"):
                raise  # es un problema de conexión, no del SQL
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
            intento_fallido = (sql, error.orig.diag.message_primary or codigo)
