from collections.abc import Callable
from typing import Annotated, Any, TypeVar

from fastapi import APIRouter, Depends
from pydantic import BaseModel, StringConstraints
from sqlalchemy.exc import OperationalError

from app.agent.llm import ErrorIA, LimiteIA
from app.agent.plan_analyzer import analizar
from app.agent.service import ErrorConsulta, ejecutar_editado, responder
from app.agent.sql_generator import Anterior, PreguntaSinRespuesta
from app.api.errors import http_error
from app.api.status import ReadonlyEngine, sin_conexion
from app.config import get_settings
from app.db.engine import get_audit_engine
from app.db.executor import Resultado
from app.security.audit import Auditor, ErrorAuditoria, crear_auditor
from app.security.validator import SQLNoPermitido

router = APIRouter()
T = TypeVar("T")


def get_auditor() -> Auditor:
    return crear_auditor(get_audit_engine())


AuditorDep = Annotated[Auditor, Depends(get_auditor)]
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
Sql = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10_000)]


class PreviousTurn(BaseModel):
    question: Question
    sql: Sql


class AskRequest(BaseModel):
    question: Question
    previous: PreviousTurn | None = None


class ExecuteRequest(BaseModel):
    sql: Sql
    question: Question | None = None


class QueryResponse(BaseModel):
    sql: str
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool
    duration_ms: int


class PlanStep(BaseModel):
    depth: int
    operation: str
    table: str | None
    index: str | None
    rows: int
    estimated_rows: int
    ms: float


class PlanResponse(BaseModel):
    explanation: str
    total_ms: float
    steps: list[PlanStep]
    index_sql: str | None
    # Con el modo administrador apagado, la sugerencia solo se puede copiar
    can_propose: bool


def a_respuesta(sql: str, resultado: Resultado) -> QueryResponse:
    return QueryResponse(
        sql=sql,
        columns=resultado.columnas,
        rows=resultado.filas,
        truncated=resultado.truncado,
        duration_ms=resultado.duracion_ms,
    )


def traducir_errores(accion: Callable[[], T]) -> T:
    """Ejecuta la acción y traduce sus errores a códigos HTTP."""
    try:
        return accion()
    except LimiteIA as error:
        raise http_error(429, str(error)) from error
    except ErrorIA as error:
        raise http_error(502, str(error)) from error
    except (PreguntaSinRespuesta, SQLNoPermitido) as error:
        raise http_error(422, str(error)) from error
    except ErrorConsulta as error:
        raise http_error(422, str(error), error.sql) from error
    except ErrorAuditoria as error:
        raise http_error(503, str(error)) from error
    except OperationalError as error:
        raise sin_conexion(error) from error


@router.post("/ask")
def ask(body: AskRequest, engine: ReadonlyEngine, auditar: AuditorDep) -> QueryResponse:
    anterior = Anterior(body.previous.question, body.previous.sql) if body.previous else None
    respuesta = traducir_errores(lambda: responder(body.question, engine, auditar, anterior))
    return a_respuesta(respuesta.sql, respuesta.resultado)


@router.post("/execute")
def execute(body: ExecuteRequest, engine: ReadonlyEngine, auditar: AuditorDep) -> QueryResponse:
    """Corre SQL editado por el usuario. No usa la IA."""
    respuesta = traducir_errores(
        lambda: ejecutar_editado(body.sql, body.question, engine, auditar))
    return a_respuesta(respuesta.sql, respuesta.resultado)


@router.post("/plan")
def plan(body: ExecuteRequest, engine: ReadonlyEngine, auditar: AuditorDep) -> PlanResponse:
    """Explica por qué tarda una consulta y sugiere un índice si ayuda."""
    analisis = traducir_errores(lambda: analizar(body.sql, body.question, engine, auditar))
    return PlanResponse(
        explanation=analisis.explicacion,
        total_ms=analisis.total_ms,
        steps=[PlanStep(depth=p.nivel, operation=p.operacion, table=p.tabla, index=p.indice,
                        rows=p.filas, estimated_rows=p.filas_estimadas, ms=p.ms)
               for p in analisis.pasos],
        index_sql=analisis.indice_sql,
        can_propose=get_settings().admin_enabled,
    )
