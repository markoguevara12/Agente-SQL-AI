"""Flujo del modo consulta: pregunta, SQL, validación, ejecución y auditoría.

Cada intento deja un registro, incluidos los que no llegan a ejecutarse.
"""

import logging
import time
from dataclasses import dataclass

from sqlalchemy.exc import DBAPIError

from app.agent.llm import ErrorIA
from app.agent.rules import ReglaNoEntendida
from app.agent.sql_generator import Anterior, PreguntaSinRespuesta, generar_sql
from app.db.bases import Base
from app.db.executor import Resultado, ejecutar_consulta
from app.db.motores import clasificar
from app.db.reglas import ReglaNueva, Reglas
from app.db.schema import describir_esquema, leer_esquema
from app.security.audit import Auditor, Registro
from app.security.validator import SQLNoPermitido, validar_consulta

logger = logging.getLogger(__name__)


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
    pregunta: str, base: Base, auditar: Auditor, anterior: Anterior | None = None,
    reglas: Reglas = Reglas(),
) -> Respuesta | ReglaNueva:
    """Genera el SQL con la IA y lo ejecuta. Si falla por sintaxis, la IA lo corrige una vez.

    Si el usuario dictó una regla de negocio, la devuelve sin guardarla: falta que la confirme.
    """
    esquema = describir_esquema(leer_esquema(base))
    intento_fallido = None
    while True:
        try:
            generado = generar_sql(pregunta, esquema, base.motor, anterior, intento_fallido,
                                   reglas)
        except (PreguntaSinRespuesta, ReglaNoEntendida, ErrorIA) as error:
            estado = "error" if isinstance(error, ErrorIA) else "rechazada"
            auditar(Registro(pregunta, estado, error=str(error)))
            raise
        if isinstance(generado, ReglaNueva):
            auditar(Registro(pregunta, "propuesta"))
            return generado
        try:
            return _validar_y_ejecutar(pregunta, generado, base, auditar)
        except ErrorConsulta as error:
            if not error.detalle_sql:
                raise
            if intento_fallido:
                raise ErrorConsulta("La base rechazó el SQL generado. Probá reformular "
                                    "la pregunta.", error.sql) from error
            intento_fallido = (error.sql, error.detalle_sql)


def ejecutar_editado(
    sql: str, pregunta: str | None, base: Base, auditar: Auditor
) -> Respuesta:
    """Corre SQL escrito o editado por el usuario, con los mismos controles que el de la IA."""
    etiqueta = "[SQL manual]" + (f" {pregunta}" if pregunta else "")
    try:
        return _validar_y_ejecutar(etiqueta, sql, base, auditar)
    except ErrorConsulta as error:
        if not error.detalle_sql:
            raise
        raise ErrorConsulta(f"Error en el SQL: {error.detalle_sql}", error.sql) from error


def _validar_y_ejecutar(
    pregunta: str, sql_original: str, base: Base, auditar: Auditor
) -> Respuesta:
    try:
        sql = validar_consulta(sql_original, [t.nombre for t in leer_esquema(base)],
                               base.motor.dialecto, base.esquemas)
    except SQLNoPermitido as error:
        auditar(Registro(pregunta, "rechazada", sql=sql_original, error=str(error)))
        raise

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
    return Respuesta(sql, resultado)
