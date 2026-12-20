import logging

from fastapi import HTTPException

from app.config import get_settings

logger = logging.getLogger(__name__)

CONFIGURACION = "Hay un problema de configuración en el servidor. El detalle quedó en el registro."


def http_error(status: int, mensaje: str, sql: str | None = None) -> HTTPException:
    return HTTPException(status_code=status, detail={"message": mensaje, "sql": sql})


def error_interno(error: Exception, status: int = 503) -> HTTPException:
    """Un error de configuración: puede nombrar variables, usuarios o archivos. Va solo al log."""
    logger.error("%s: %s", type(error).__name__, error)
    return http_error(status, CONFIGURACION)


def fuera_de_la_demo() -> None:
    """Para lo que en la demo pública solo se mira: guardar conexiones o reglas."""
    if get_settings().demo_mode:
        raise http_error(403, "Disponible en la versión local.")
