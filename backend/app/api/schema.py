from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.exc import DBAPIError

from app.agent.explainer import Explicacion, explicar_tabla
from app.agent.llm import ErrorIA, LimiteIA
from app.api.errors import error_interno, http_error
from app.api.status import BaseDep, sin_conexion
from app.db.bases import Base
from app.db.descripciones import DescripcionesInvalidas
from app.db.relations import listar_relaciones
from app.db.schema import Tabla, describir_esquema, leer_esquema
from app.security.cuota import cuota_de_preguntas

router = APIRouter()


class ColumnInfo(BaseModel):
    name: str
    type: str
    comment: str | None
    primary_key: bool


class TableSchema(BaseModel):
    name: str
    comment: str | None
    columns: list[ColumnInfo]


class Relation(BaseModel):
    table: str
    columns: list[str]
    target_table: str
    target_columns: list[str]
    inferred: bool


class SchemaResponse(BaseModel):
    tables: list[TableSchema]
    relations: list[Relation]


def _leer(base: Base) -> tuple[Tabla, ...]:
    try:
        return leer_esquema(base)
    except DBAPIError as error:
        raise sin_conexion(error, base.perfil.etiqueta) from error
    except DescripcionesInvalidas as error:
        raise error_interno(error, 500) from error


@router.get("/schema")
def schema(base: BaseDep) -> SchemaResponse:
    tablas = _leer(base)
    return SchemaResponse(
        tables=[
            TableSchema(name=t.nombre, comment=t.comentario, columns=[
                ColumnInfo(name=c.nombre, type=c.tipo, comment=c.comentario,
                           primary_key=c.nombre in t.llave_primaria)
                for c in t.columnas
            ])
            for t in tablas
        ],
        relations=[
            Relation(table=r.tabla, columns=list(r.columnas), target_table=r.tabla_destino,
                     target_columns=list(r.columnas_destino), inferred=r.deducida)
            for r in listar_relaciones(tablas)
        ],
    )


@router.post("/tables/{name}/explain", dependencies=[Depends(cuota_de_preguntas)])
def explain(name: str, base: BaseDep) -> Explicacion:
    tablas = _leer(base)
    if name not in {t.nombre for t in tablas}:
        raise http_error(404, "Esa tabla no existe.")
    try:
        return explicar_tabla(name, describir_esquema(tablas))
    except LimiteIA as error:
        raise http_error(429, str(error)) from error
    except ErrorIA as error:
        raise http_error(502, str(error)) from error
