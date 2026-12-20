from collections.abc import Callable
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Depends
from pydantic import BaseModel, StringConstraints
from sqlalchemy.exc import DBAPIError

from app.agent.complementos import Complementos
from app.agent.llm import ErrorIA, LimiteIA
from app.agent.plan_analyzer import analizar
from app.agent.presentation import Formato, presentar
from app.agent.rules import ReglaNoEntendida
from app.agent.examples import partes_guardadas
from app.agent.service import (
    ErrorConsulta, Respuestas, ejecutar_editado, ejecutar_guardado, responder,
)
from app.agent.sql_generator import Anterior, PreguntaSinRespuesta
from app.api.errors import error_interno, http_error
from app.api.rules import ReglasDep, RuleBook, RulesEngine, a_libro
from app.api.status import BaseDep, sin_conexion
from app.config import get_settings
from app.db.bases import Base, Perfil
from app.db.descripciones import DescripcionesInvalidas
from app.db.engine import get_app_engine
from app.db.executor import Resultado
from app.db.motores import MOTORES
from app.db.reglas import ReglaNueva
from app.security.audit import Auditor, ErrorAuditoria, crear_auditor
from app.security.cuota import cobrar_pregunta, cuota_de_preguntas, visitante
from app.security.validator import SQLNoPermitido

router = APIRouter()
T = TypeVar("T")


def get_auditor(base: BaseDep) -> Auditor:
    return crear_auditor(get_app_engine(), base.perfil.nombre, "web")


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


class KpiTrend(BaseModel):
    direction: Literal["up", "down", "flat"]
    good: bool | None


class Kpi(BaseModel):
    label: str
    text: str
    value: float | None
    detail: str | None
    trend: KpiTrend | None
    spark: list[float]


class ChartData(BaseModel):
    """Filas para el gráfico, agrupadas por la base: las más grandes y el resto en «Otros»."""

    columns: list[str]
    rows: list[list[Any]]
    others: bool


class QueryResponse(BaseModel):
    sql: str
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool
    duration_ms: int
    titles: list[str]
    formats: list[Formato]
    currency: str | None  # símbolo para las columnas de dinero
    summary: str
    additive: list[bool]  # columnas cuyos valores se pueden sumar
    complete: bool  # las filas son todas las partes del total
    kpis: list[list[Kpi]]  # por columna
    total_rows: int | None = None  # filas del resultado completo, sin el tope
    chart: ChartData | None = None


class PartResponse(BaseModel):
    """Una consulta de una pregunta de varias partes. Si falló, result va vacío y error dice por qué."""

    title: str | None
    sql: str
    result: QueryResponse | None
    error: str | None


class MultiResponse(BaseModel):
    parts: list[PartResponse]


class RuleDraft(BaseModel):
    type: str
    value: float
    group: str | None
    code: str | None
    patterns: list[str]


class RuleProposal(BaseModel):
    """Regla dictada en el chat. No se guarda hasta que el usuario la confirma en POST /rules."""

    rule: RuleDraft
    # Lo que ya hay, para saber si el grupo existe o si reemplaza a otra regla
    book: RuleBook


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


def a_respuesta(
    sql: str, resultado: Resultado, perfil: Perfil, extra: Complementos | None = None
) -> QueryResponse:
    presentacion = presentar(resultado, perfil.moneda, sql, MOTORES[perfil.motor].dialecto,
                             complementos=extra)
    return QueryResponse(
        sql=sql,
        columns=resultado.columnas,
        rows=resultado.filas,
        truncated=resultado.truncado,
        duration_ms=resultado.duracion_ms,
        titles=presentacion.titulos,
        formats=presentacion.formatos,
        currency=presentacion.simbolo,
        summary=presentacion.resumen,
        additive=presentacion.sumables,
        complete=presentacion.completo,
        kpis=[[Kpi(label=t.etiqueta, text=t.texto, value=t.valor, detail=t.detalle, spark=t.serie,
                   trend=t.variacion and KpiTrend(direction=t.variacion.sentido,
                                                  good=t.variacion.buena))
               for t in tarjetas] for tarjetas in presentacion.tarjetas],
        total_rows=extra.filas if extra else None,
        chart=ChartData(columns=extra.grafico_columnas, rows=extra.grafico_filas,
                        others=extra.otros)
        if extra and extra.grafico_filas is not None else None,
    )


def traducir_errores(accion: Callable[[], T], base: Base) -> T:
    """Ejecuta la acción y traduce sus errores a códigos HTTP."""
    try:
        return accion()
    except LimiteIA as error:
        raise http_error(429, str(error)) from error
    except ErrorIA as error:
        raise http_error(502, str(error)) from error
    except (PreguntaSinRespuesta, ReglaNoEntendida, SQLNoPermitido) as error:
        raise http_error(422, str(error)) from error
    except ErrorConsulta as error:
        raise http_error(422, str(error), error.sql) from error
    except ErrorAuditoria as error:
        raise http_error(503, str(error)) from error
    except DescripcionesInvalidas as error:
        raise error_interno(error, 500) from error
    except DBAPIError as error:
        raise sin_conexion(error, base.perfil.etiqueta) from error


@router.post("/ask")
def ask(
    body: AskRequest, base: BaseDep, auditar: AuditorDep, reglas: ReglasDep,
    app: RulesEngine, quien: Annotated[str, Depends(visitante)],
) -> QueryResponse | MultiResponse | RuleProposal:
    if get_settings().demo_mode and not body.previous:
        # Las preguntas de ejemplo tienen su SQL guardado: no gastan la IA
        partes = traducir_errores(
            lambda: partes_guardadas(app, base.perfil.nombre, body.question), base)
        if partes:
            guardada = traducir_errores(
                lambda: ejecutar_guardado(partes, body.question, base, auditar), base)
            if isinstance(guardada, Respuestas):
                return a_varias(guardada, base)
            return a_respuesta(guardada.sql, guardada.resultado, base.perfil,
                               guardada.complementos)
    cobrar_pregunta(quien)
    anterior = Anterior(body.previous.question, body.previous.sql) if body.previous else None
    respuesta = traducir_errores(
        lambda: responder(body.question, base, auditar, anterior, reglas), base)
    if isinstance(respuesta, ReglaNueva):
        return RuleProposal(
            rule=RuleDraft(type=respuesta.tipo, value=respuesta.valor, group=respuesta.grupo,
                           code=respuesta.codigo, patterns=respuesta.patrones),
            book=a_libro(reglas))
    if isinstance(respuesta, Respuestas):
        return a_varias(respuesta, base)
    return a_respuesta(respuesta.sql, respuesta.resultado, base.perfil, respuesta.complementos)


def a_varias(respuesta: Respuestas, base: Base) -> MultiResponse:
    return MultiResponse(parts=[
        PartResponse(title=p.titulo, sql=p.sql, error=p.error,
                     result=p.resultado and a_respuesta(p.sql, p.resultado, base.perfil,
                                                        p.complementos))
        for p in respuesta.partes])


@router.post("/execute")
def execute(body: ExecuteRequest, base: BaseDep, auditar: AuditorDep) -> QueryResponse:
    """Corre SQL editado por el usuario. No usa la IA."""
    respuesta = traducir_errores(
        lambda: ejecutar_editado(body.sql, body.question, base, auditar), base)
    return a_respuesta(respuesta.sql, respuesta.resultado, base.perfil, respuesta.complementos)


@router.post("/plan", dependencies=[Depends(cuota_de_preguntas)])
def plan(body: ExecuteRequest, base: BaseDep, auditar: AuditorDep) -> PlanResponse:
    """Explica por qué tarda una consulta y sugiere un índice si ayuda."""
    analisis = traducir_errores(lambda: analizar(body.sql, body.question, base, auditar), base)
    return PlanResponse(
        explanation=analisis.explicacion,
        total_ms=analisis.total_ms,
        steps=[PlanStep(depth=p.nivel, operation=p.operacion, table=p.tabla, index=p.indice,
                        rows=p.filas, estimated_rows=p.filas_estimadas, ms=p.ms)
               for p in analisis.pasos],
        index_sql=analisis.indice_sql,
        can_propose=get_settings().admin_enabled and base.perfil.modo == "administrador",
    )
