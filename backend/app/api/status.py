import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import Engine, func, inspect, literal, select, table
from sqlalchemy.exc import DBAPIError

from app.config import get_settings
from app.db import disponibles
from app.db.bases import Base, Perfil, PerfilInvalido, abrir, explicar_fallo, listar_perfiles
from app.api.errors import error_interno
from app.db.engine import get_app_engine

logger = logging.getLogger(__name__)
router = APIRouter()


def sin_conexion(error: DBAPIError, base: str | None = None) -> HTTPException:
    """base: la etiqueta de la base conectada; None, agente_app."""
    # El detalle va al log: puede incluir host y usuario
    logger.warning("No se pudo consultar la base %s: %s", base or "agente_app", error)
    return HTTPException(status_code=503, detail=explicar_fallo(error, base))


def get_perfiles(app: Annotated[Engine, Depends(get_app_engine)]) -> list[Perfil]:
    try:
        return de_la_demo(listar_perfiles(app))
    except DBAPIError as error:
        raise sin_conexion(error) from error


def de_la_demo(perfiles: list[Perfil]) -> list[Perfil]:
    """En la demo, solo las bases fijas y en su orden: la primera es la que se abre."""
    settings = get_settings()
    if not settings.demo_mode:
        return perfiles
    orden = settings.bases_de_la_demo
    return sorted((p for p in perfiles if p.nombre in orden), key=lambda p: orden.index(p.nombre))


PerfilesDep = Annotated[list[Perfil], Depends(get_perfiles)]


def get_base(
    perfiles: PerfilesDep, base: Annotated[str | None, Query(max_length=40)] = None
) -> Base:
    """La base pedida con ?base=, o la primera de los perfiles."""
    return elegir_base(perfiles, base)


def elegir_base(perfiles: list[Perfil], base: str | None) -> Base:
    elegido = next((p for p in perfiles if base in (None, p.nombre)), None)
    if elegido is None:
        raise HTTPException(status_code=404, detail="Esa base no está configurada.")
    try:
        return abrir(elegido)
    except PerfilInvalido as error:
        raise error_interno(error) from error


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
def databases(
    perfiles: PerfilesDep, base: Annotated[str | None, Query(max_length=40)] = None
) -> list[DatabaseInfo]:
    """Las que responden, y la que está en uso aunque no responda.

    En la demo, todas: son fijas, y una lejana puede tardar en abrir la primera conexión.
    """
    if get_settings().demo_mode:
        return describir(perfiles)
    vivas = disponibles.responden(perfiles, en_uso=base)
    return describir([p for p in perfiles if p.nombre in vivas or p.nombre == base])


def describir(perfiles: list[Perfil]) -> list[DatabaseInfo]:
    return [DatabaseInfo(name=p.nombre, label=p.etiqueta, engine=p.motor,
                         admin=p.modo == "administrador") for p in perfiles]


@router.get("/ping")
def ping() -> dict[str, str]:
    """Para mantener despierto el servicio (cron-job.org). No toca ninguna base: si despertara
    a Neon cada pocos minutos, gastaría sus horas de cómputo gratis."""
    return {"status": "ok"}


@router.get("/health")
def health(base: BaseDep) -> Health:
    try:
        with base.engine.connect() as conn:
            conn.execute(select(literal(1))).scalar_one()
    except DBAPIError as error:
        raise sin_conexion(error, base.perfil.etiqueta) from error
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
        raise sin_conexion(error, base.perfil.etiqueta) from error
