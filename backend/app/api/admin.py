from collections.abc import Callable
from typing import Annotated, TypeVar

from fastapi import APIRouter, Depends
from pydantic import BaseModel, StringConstraints
from sqlalchemy import Engine

from app.agent.admin import (
    ConfirmacionIncorrecta, PropuestaInvalida, aprobar, proponer, rechazar,
)
from app.api.ask import AuditorDep, QueryResponse, Question, Sql, a_respuesta, traducir_errores
from app.api.errors import http_error
from app.api.status import BaseDep
from app.config import get_settings
from app.db.engine import get_admin_engine
from app.security.admin_access import exigir_administrador

publico = APIRouter(prefix="/admin")
router = APIRouter(prefix="/admin", dependencies=[Depends(exigir_administrador)])


def engine_de_administrador(base: BaseDep) -> Engine:
    if base.perfil.modo != "administrador":
        raise http_error(403, f"{base.perfil.etiqueta} solo permite el modo consulta.")
    return get_admin_engine(base.perfil)


AdminEngine = Annotated[Engine, Depends(engine_de_administrador)]
T = TypeVar("T")


class AdminStatus(BaseModel):
    enabled: bool


class ProposalRequest(BaseModel):
    request: Question
    # Con SQL propio no se usa la IA para generarlo, pero lleva los mismos controles
    sql: Sql | None = None


class ProposalResponse(BaseModel):
    id: str
    request: str
    sql: str
    kind: str
    tables: list[str]
    cascades_to: list[str]
    explanation: str | None
    risk: str | None
    confirmation: str | None
    affected_rows: int | None
    affected_exact: bool
    table_rows: int | None


class ApprovalRequest(BaseModel):
    approved_by: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2,
                                                  max_length=80)]
    confirmation: Annotated[str, StringConstraints(max_length=500)] = ""


class ExecutionResponse(BaseModel):
    affected_rows: int | None
    duration_ms: int
    result: QueryResponse | None


def _traducir(accion: Callable[[], T]) -> T:
    try:
        return traducir_errores(accion)
    except ConfirmacionIncorrecta as error:
        raise http_error(422, str(error)) from error
    except PropuestaInvalida as error:
        raise http_error(410, str(error)) from error


@publico.get("/status")
def status() -> AdminStatus:
    return AdminStatus(enabled=get_settings().admin_enabled)


@router.post("/session")
def session() -> AdminStatus:
    """Solo comprueba la clave."""
    return AdminStatus(enabled=True)


@router.post("/proposals")
def create(
    body: ProposalRequest, lectura: BaseDep, admin: AdminEngine, auditar: AuditorDep
) -> ProposalResponse:
    p = _traducir(lambda: proponer(body.request, body.sql, lectura, admin, auditar))
    return ProposalResponse(
        id=p.id, request=p.pedido, sql=p.operacion.sql, kind=p.operacion.tipo,
        tables=sorted({*p.operacion.tablas, *p.operacion.objetivos}),
        cascades_to=list(p.impacto.en_cadena),
        explanation=p.explicacion, risk=p.operacion.riesgo, confirmation=p.confirmacion,
        affected_rows=p.impacto.filas, affected_exact=p.impacto.exacto,
        table_rows=p.impacto.total_tabla,
    )


@router.post("/proposals/{proposal_id}/approve")
def approve(
    proposal_id: str, body: ApprovalRequest, lectura: BaseDep, admin: AdminEngine,
    auditar: AuditorDep,
) -> ExecutionResponse:
    e = _traducir(lambda: aprobar(proposal_id, body.approved_by, body.confirmation, lectura,
                                  admin, auditar))
    return ExecutionResponse(
        affected_rows=e.filas_afectadas, duration_ms=e.duracion_ms,
        result=a_respuesta("", e.resultado, lectura.perfil.moneda) if e.resultado else None,
    )


@router.post("/proposals/{proposal_id}/reject", status_code=204)
def reject(proposal_id: str, lectura: BaseDep, auditar: AuditorDep) -> None:
    _traducir(lambda: rechazar(proposal_id, lectura, auditar))
