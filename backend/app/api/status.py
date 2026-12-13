import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import Engine, func, inspect, literal, select, table
from sqlalchemy.exc import DBAPIError

from app.db.bases import Base, Perfil, PerfilInvalido, abrir, listar_perfiles
from app.db.engine import get_app_engine

logger = logging.getLogger(__name__)
router = APIRouter()


def sin_conexion(error: DBAPIError) -> HTTPException:
    # El detalle va al log: puede incluir host y usuario
    logger.warning("No se pudo consultar la base: %s", error)
    return HTTPException(status_code=503, detail="No hay conexión con la base de datos")


def get_perfiles(app: Annotated[Engine, Depends(get_app_engine)]) -> list[Perfil]:
    try:
        return listar_perfiles(app)
    except DBAPIError as error:
        raise sin_conexion(error) from error


PerfilesDep = Annotated[list[Perfil], Depends(get_perfiles)]


def get_base(
    perfiles: PerfilesDep, base: Annotated[str | None, Query(max_length=40)] = None
) -> Base:
    """La base pedida con ?base=, o la primera de los perfiles."""
    elegido = next((p for p in perfiles if base in (None, p.nombre)), None)
    if elegido is None:
        raise HTTPException(status_code=404, detail="Esa base no está configurada.")
    try:
        return abrir(elegido)
    except PerfilInvalido as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


BaseDep = Annotated[Base, Depends(get_base)]


class Health(BaseModel):
    status: Literal["ok"]
    database: str


class TableInfo(BaseModel):
    name: str
    rows: int


class DatabaseInfo(BaseModel):
    name: str
    label: str
    engine: str
    admin: bool


@router.get("/databases")
def databases(perfiles: PerfilesDep) -> list[DatabaseInfo]:
    return [DatabaseInfo(name=p.nombre, label=p.etiqueta, engine=p.motor,
                         admin=p.modo == "administrador") for p in perfiles]


@router.get("/health")
def health(base: BaseDep) -> Health:
    try:
        with base.engine.connect() as conn:
            conn.execute(select(literal(1))).scalar_one()
    except DBAPIError as error:
        raise sin_conexion(error) from error
    return Health(status="ok", database=base.perfil.base)


@router.get("/tables")
def tables(base: BaseDep) -> list[TableInfo]:
    try:
        with base.engine.connect() as conn:
            return [
                TableInfo(
                    name=nombre,
                    rows=conn.execute(select(func.count()).select_from(table(nombre))).scalar_one(),
                )
                for nombre in sorted(inspect(conn).get_table_names(schema=base.perfil.esquema))
            ]
    except DBAPIError as error:
        raise sin_conexion(error) from error
