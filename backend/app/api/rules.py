from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import Connection, Engine
from sqlalchemy.exc import DBAPIError

from app.api.errors import fuera_de_la_demo, http_error
from app.api.status import BaseDep, sin_conexion
from app.db import reglas as db
from app.db.bases import Base
from app.db.productos import contar as contar_productos
from app.db.reglas import ErrorRegla, NoExiste, ReglaNueva, Reglas, get_rules_engine

router = APIRouter()
RulesEngine = Annotated[Engine, Depends(get_rules_engine)]


class Group(BaseModel):
    id: int
    name: str
    patterns: list[str]
    products: int | None = None  # cuántos productos entran; None si no se contaron


class Rule(BaseModel):
    id: int
    type: db.Tipo
    value: float
    group_id: int | None
    code: str | None


class RuleBook(BaseModel):
    groups: list[Group]
    rules: list[Rule]


class GroupInput(BaseModel):
    name: db.Nombre
    patterns: Annotated[db.Patrones, Field(min_length=1)]


def a_libro(reglas: Reglas, productos: dict[int, int] | None = None) -> RuleBook:
    productos = productos or {}
    return RuleBook(
        groups=[Group(id=g.id, name=g.nombre, patterns=list(g.patrones),
                      products=productos.get(g.id)) for g in reglas.grupos],
        rules=[Rule(id=r.id, type=r.tipo, value=r.valor, group_id=r.grupo_id, code=r.codigo)
               for r in reglas.reglas],
    )


def get_reglas(base: BaseDep, engine: RulesEngine) -> Reglas:
    """Si no se pueden leer, la consulta falla: ignorarlas daría otra respuesta sin avisar."""
    try:
        with engine.connect() as conn:
            return db.leer(conn, base.perfil.nombre)
    except DBAPIError as error:
        raise sin_conexion(error) from error


ReglasDep = Annotated[Reglas, Depends(get_reglas)]


def _cambiar(engine: Engine, base: Base, cambio: Callable[[Connection], None]) -> RuleBook:
    """Hace el cambio y devuelve cómo quedó todo."""
    try:
        with engine.begin() as conn:
            cambio(conn)
            reglas = db.leer(conn, base.perfil.nombre)
    except NoExiste as error:
        raise http_error(404, str(error)) from error
    except ErrorRegla as error:
        raise http_error(422, str(error)) from error
    except DBAPIError as error:
        raise sin_conexion(error) from error
    return a_libro(reglas, contar_productos(base, reglas.grupos))


@router.get("/rules")
def rules(reglas: ReglasDep, base: BaseDep) -> RuleBook:
    return a_libro(reglas, contar_productos(base, reglas.grupos))


@router.post("/rules", dependencies=[Depends(fuera_de_la_demo)])
def save_rule(body: ReglaNueva, base: BaseDep, engine: RulesEngine) -> RuleBook:
    """Crea una regla, o cambia el valor de la que ya había para lo mismo."""
    nombre = base.perfil.nombre
    return _cambiar(engine, base, lambda conn: db.guardar(conn, nombre, body))


@router.delete("/rules/{id}", dependencies=[Depends(fuera_de_la_demo)])
def delete_rule(id: int, base: BaseDep, engine: RulesEngine) -> RuleBook:
    nombre = base.perfil.nombre
    return _cambiar(engine, base, lambda conn: db.borrar_regla(conn, nombre, id))


@router.put("/groups/{id}", dependencies=[Depends(fuera_de_la_demo)])
def update_group(id: int, body: GroupInput, base: BaseDep, engine: RulesEngine) -> RuleBook:
    nombre = base.perfil.nombre
    return _cambiar(engine, base,
                    lambda conn: db.cambiar_grupo(conn, nombre, id, body.name, body.patterns))


@router.delete("/groups/{id}", dependencies=[Depends(fuera_de_la_demo)])
def delete_group(id: int, base: BaseDep, engine: RulesEngine) -> RuleBook:
    """Borra también sus reglas."""
    nombre = base.perfil.nombre
    return _cambiar(engine, base, lambda conn: db.borrar_grupo(conn, nombre, id))
