from collections.abc import Callable
from typing import Annotated, TypeVar

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, StringConstraints
from sqlalchemy import Engine
from sqlalchemy.exc import DBAPIError

from app.agent.admin import (
    ConfirmacionIncorrecta, PropuestaInvalida, aprobar, proponer, rechazar,
)
from app.api.ask import QueryResponse, Question, Sql, a_respuesta, traducir_errores
from app.api.errors import http_error
from app.api.status import DatabaseInfo, de_la_demo, describir, elegir_base, sin_conexion
from app.security.cuota import cuota_de_preguntas
from app.config import get_settings
from app.db.bases import Base, Perfil, listar_perfiles
from app.db.engine import get_admin_engine, get_app_engine
from app.security.admin_access import exigir_administrador
from app.security.audit import Auditor, crear_auditor

publico = APIRouter(prefix="/admin")
router = APIRouter(prefix="/admin", dependencies=[Depends(exigir_administrador)])


def get_admin_perfiles(app: Annotated[Engine, Depends(get_app_engine)]) -> list[Perfil]:
    """Todas, también las que el modo consulta no ve."""
    try:
        return de_la_demo(listar_perfiles(app, administrar=True))
    except DBAPIError as error:
        raise sin_conexion(error) from error


AdminPerfiles = Annotated[list[Perfil], Depends(get_admin_perfiles)]


def get_admin_base(
    perfiles: AdminPerfiles, base: Annotated[str | None, Query(max_length=40)] = None
) -> Base:
    return elegir_base(perfiles, base)


BaseDep = Annotated[Base, Depends(get_admin_base)]


def get_admin_auditor(base: BaseDep) -> Auditor:
    return crear_auditor(get_app_engine(), base.perfil.nombre, "web")


AuditorDep = Annotated[Auditor, Depends(get_admin_auditor)]


def engine_de_administrador(base: BaseDep) -> Engine:
    if base.perfil.solo_administrador:
        return base.engine  # su propio usuario puede escribir
    if base.perfil.modo != "administrador":
        raise http_error(403, f"{base.perfil.etiqueta} solo permite el modo consulta.")
    return get_admin_engine(base.perfil)


AdminEngine = Annotated[Engine, Depends(engine_de_administrador)]
T = TypeVar("T")


class AdminStatus(BaseModel):
    enabled: bool
    # La demo: se entra sin clave, y lo que se aprueba se ejecuta y se revierte
    demo: bool = False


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
    # En la demo, lo que no se puede revertir queda solo como propuesta
    can_run: bool = True


class ApprovalRequest(BaseModel):
    approved_by: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2,
                                                  max_length=80)]
    confirmation: Annotated[str, StringConstraints(max_length=500)] = ""


class ExecutionResponse(BaseModel):
    affected_rows: int | None
    duration_ms: int
    result: QueryResponse | None
    reverted: bool = False  # la demo: se ejecutó y se deshizo


def _traducir(accion: Callable[[], T], base: Base) -> T:
    try:
        return traducir_errores(accion, base)
    except ConfirmacionIncorrecta as error:
        raise http_error(422, str(error)) from error
    except PropuestaInvalida as error:
        raise http_error(410, str(error)) from error


@publico.get("/status")
def status() -> AdminStatus:
    settings = get_settings()
    return AdminStatus(enabled=settings.admin_enabled, demo=settings.demo_mode)


@router.post("/session")
def session() -> AdminStatus:
    """Solo comprueba la clave."""
    return AdminStatus(enabled=True, demo=get_settings().demo_mode)


@router.get("/databases")
def databases(perfiles: AdminPerfiles) -> list[DatabaseInfo]:
    """Las que se pueden administrar."""
    return describir([p for p in perfiles if p.solo_administrador or p.modo == "administrador"])


@router.post("/proposals", dependencies=[Depends(cuota_de_preguntas)])
def create(
    body: ProposalRequest, lectura: BaseDep, admin: AdminEngine, auditar: AuditorDep
) -> ProposalResponse:
    p = _traducir(lambda: proponer(body.request, body.sql, lectura, admin, auditar), lectura)
    return ProposalResponse(
        id=p.id, request=p.pedido, sql=p.operacion.sql, kind=p.operacion.tipo,
        tables=sorted({*p.operacion.tablas, *p.operacion.objetivos}),
        cascades_to=list(p.impacto.en_cadena),
        explanation=p.explicacion, risk=p.operacion.riesgo, confirmation=p.confirmacion,
        affected_rows=p.impacto.filas, affected_exact=p.impacto.exacto,
        table_rows=p.impacto.total_tabla,
        can_run=not (get_settings().demo_mode and p.operacion.tipo == "mantenimiento"),
    )


@router.post("/proposals/{proposal_id}/approve")
def approve(
    proposal_id: str, body: ApprovalRequest, lectura: BaseDep, admin: AdminEngine,
    auditar: AuditorDep,
) -> ExecutionResponse:
    e = _traducir(lambda: aprobar(proposal_id, body.approved_by, body.confirmation, lectura,
                                  admin, auditar), lectura)
    return ExecutionResponse(
        affected_rows=e.filas_afectadas, duration_ms=e.duracion_ms, reverted=e.revertida,
        result=a_respuesta("", e.resultado, lectura.perfil) if e.resultado else None,
    )


@router.post("/proposals/{proposal_id}/reject", status_code=204)
def reject(proposal_id: str, lectura: BaseDep, auditar: AuditorDep) -> None:
    _traducir(lambda: rechazar(proposal_id, lectura, auditar), lectura)
