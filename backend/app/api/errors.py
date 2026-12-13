from fastapi import HTTPException


def http_error(status: int, mensaje: str, sql: str | None = None) -> HTTPException:
    return HTTPException(status_code=status, detail={"message": mensaje, "sql": sql})
