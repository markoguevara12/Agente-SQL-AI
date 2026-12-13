import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import Engine, func, inspect, select, table, text
from sqlalchemy.exc import OperationalError

from app.db.engine import get_readonly_engine

logger = logging.getLogger(__name__)
router = APIRouter()

ReadonlyEngine = Annotated[Engine, Depends(get_readonly_engine)]


class Health(BaseModel):
    status: Literal["ok"]
    database: str


class TableInfo(BaseModel):
    name: str
    rows: int


def _sin_conexion(error: OperationalError) -> HTTPException:
    # El detalle va al log: puede incluir host y usuario
    logger.warning("No se pudo consultar la base: %s", error)
    return HTTPException(status_code=503, detail="No hay conexión con la base de datos")


@router.get("/health")
def health(engine: ReadonlyEngine) -> Health:
    try:
        with engine.connect() as conn:
            nombre = conn.execute(text("SELECT current_database()")).scalar_one()
    except OperationalError as error:
        raise _sin_conexion(error) from error
    return Health(status="ok", database=nombre)


@router.get("/tables")
def tables(engine: ReadonlyEngine) -> list[TableInfo]:
    try:
        with engine.connect() as conn:
            return [
                TableInfo(
                    name=nombre,
                    rows=conn.execute(select(func.count()).select_from(table(nombre))).scalar_one(),
                )
                for nombre in sorted(inspect(conn).get_table_names())
            ]
    except OperationalError as error:
        raise _sin_conexion(error) from error
