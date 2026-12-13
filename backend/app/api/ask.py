from collections.abc import Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StringConstraints
from sqlalchemy.exc import OperationalError

from app.agent.llm import ErrorIA, LimiteIA
from app.agent.service import ErrorConsulta, Respuesta, ejecutar_editado, responder
from app.agent.sql_generator import Anterior, PreguntaSinRespuesta
from app.api.status import ReadonlyEngine, sin_conexion
from app.db.engine import get_audit_engine
from app.security.audit import Auditor, ErrorAuditoria, crear_auditor
from app.security.validator import SQLNoPermitido

router = APIRouter()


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


def _error(status: int, mensaje: str, sql: str | None = None) -> HTTPException:
    return HTTPException(status_code=status, detail={"message": mensaje, "sql": sql})


def _responder_http(accion: Callable[[], Respuesta]) -> QueryResponse:
    """Ejecuta la acción y traduce sus errores a códigos HTTP."""
    try:
        respuesta = accion()
    except LimiteIA as error:
        raise _error(429, str(error)) from error
    except ErrorIA as error:
        raise _error(502, str(error)) from error
    except (PreguntaSinRespuesta, SQLNoPermitido) as error:
        raise _error(422, str(error)) from error
    except ErrorConsulta as error:
        raise _error(422, str(error), error.sql) from error
    except ErrorAuditoria as error:
        raise _error(503, str(error)) from error
    except OperationalError as error:
        raise sin_conexion(error) from error
    resultado = respuesta.resultado
    return QueryResponse(
        sql=respuesta.sql,
        columns=resultado.columnas,
        rows=resultado.filas,
        truncated=resultado.truncado,
        duration_ms=resultado.duracion_ms,
    )


@router.post("/ask")
def ask(body: AskRequest, engine: ReadonlyEngine, auditar: AuditorDep) -> QueryResponse:
    anterior = Anterior(body.previous.question, body.previous.sql) if body.previous else None
    return _responder_http(lambda: responder(body.question, engine, auditar, anterior))


@router.post("/execute")
def execute(body: ExecuteRequest, engine: ReadonlyEngine, auditar: AuditorDep) -> QueryResponse:
    """Corre SQL editado por el usuario. No usa la IA."""
    return _responder_http(lambda: ejecutar_editado(body.sql, body.question, engine, auditar))
