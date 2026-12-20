"""Registro de auditoría. Sin registro no hay respuesta."""

import logging
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Literal

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)

INSERTAR = text("""
    INSERT INTO ejecuciones
        (base, pregunta, sql, modo, estado, aprobado_por, duracion_ms, filas, error, propuesta_id,
         origen)
    VALUES (:base, :pregunta, :sql, :modo, :estado, :aprobado_por, :duracion_ms, :filas, :error,
            CAST(:propuesta_id AS uuid), :origen)
""")


class ErrorAuditoria(Exception):
    """No se pudo guardar el registro."""


@dataclass(frozen=True)
class Registro:
    pregunta: str
    estado: Literal["propuesta", "aprobada", "ejecutada", "revertida", "rechazada", "error"]
    sql: str | None = None
    modo: Literal["consulta", "administrador"] = "consulta"
    aprobado_por: str | None = None
    duracion_ms: int | None = None
    filas: int | None = None
    error: str | None = None
    # Une los pasos de una misma propuesta del modo administrador
    propuesta_id: str | None = None


Auditor = Callable[[Registro], None]
Origen = Literal["web", "mcp"]


def insertar(conn: Connection, registro: Registro, base: str, origen: Origen) -> None:
    # PostgreSQL no admite el carácter nulo: sin esto, incluirlo evitaría el registro
    valores = {c: v.replace("\x00", "") if isinstance(v, str) else v
               for c, v in asdict(registro).items()}
    conn.execute(INSERTAR, valores | {"base": base, "origen": origen})


def crear_auditor(engine: Engine, base: str, origen: Origen) -> Auditor:
    """Registra en la base propia de la app lo que se hizo sobre la base conectada."""
    def auditar(registro: Registro) -> None:
        try:
            with engine.begin() as conn:
                insertar(conn, registro, base, origen)
        except SQLAlchemyError as error:
            logger.error("No se pudo guardar la auditoría: %s", type(error).__name__)
            raise ErrorAuditoria("No se pudo registrar la consulta en la auditoría.") from error

    return auditar
