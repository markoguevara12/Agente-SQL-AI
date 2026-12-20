from fastapi import HTTPException

from app.config import get_settings


def http_error(status: int, mensaje: str, sql: str | None = None) -> HTTPException:
    return HTTPException(status_code=status, detail={"message": mensaje, "sql": sql})


def fuera_de_la_demo() -> None:
    """Para lo que en la demo pública solo se mira: guardar conexiones o reglas."""
    if get_settings().demo_mode:
        raise http_error(403, "Disponible en la versión local.")
