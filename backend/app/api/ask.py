from typing import Annotated, Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints
from sqlalchemy.exc import OperationalError

from app.agent.llm import ErrorIA, LimiteIA
from app.agent.service import ErrorConsulta, responder
from app.agent.sql_generator import PreguntaSinRespuesta
from app.api.status import ReadonlyEngine, sin_conexion
from app.security.validator import SQLNoPermitido

router = APIRouter()


class AskRequest(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class AskResponse(BaseModel):
    sql: str
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool
    duration_ms: int


def _error(status: int, mensaje: str, sql: str | None = None) -> HTTPException:
    return HTTPException(status_code=status, detail={"message": mensaje, "sql": sql})


@router.post("/ask")
def ask(body: AskRequest, engine: ReadonlyEngine) -> AskResponse:
    try:
        respuesta = responder(body.question, engine)
    except LimiteIA as error:
        raise _error(429, str(error)) from error
    except ErrorIA as error:
        raise _error(502, str(error)) from error
    except (PreguntaSinRespuesta, SQLNoPermitido) as error:
        raise _error(422, str(error)) from error
    except ErrorConsulta as error:
        raise _error(422, str(error), error.sql) from error
    except OperationalError as error:
        raise sin_conexion(error) from error
    resultado = respuesta.resultado
    return AskResponse(
        sql=respuesta.sql,
        columns=resultado.columnas,
        rows=resultado.filas,
        truncated=resultado.truncado,
        duration_ms=resultado.duracion_ms,
    )
