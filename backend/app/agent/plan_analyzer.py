"""Analiza el plan de ejecución de una consulta y sugiere un índice si ayuda."""

import logging
import re
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError

from app.agent.llm import ErrorIA, completar
from app.agent.service import ErrorConsulta
from app.config import get_settings
from app.db.schema import describir_indices, leer_esquema
from app.security.admin_validator import validar_administrador
from app.security.audit import Auditor, Registro
from app.security.validator import SQLNoPermitido, validar_consulta

logger = logging.getLogger(__name__)

INSTRUCCIONES = """\
Sos un DBA experto en rendimiento de PostgreSQL. Te doy una consulta, su plan de ejecución
real y los índices que ya existen.

Respondé solo con un objeto JSON, sin texto adicional:
{"explanation": "...", "index_sql": "CREATE INDEX ..." o null}

- explanation: en español sencillo, de dos a cuatro oraciones: en qué paso se va el tiempo,
  por qué, y qué ayudaría.
- Si la consulta tarda menos de {umbral} ms ya es rápida: decilo y devolvé index_sql null.
- index_sql: un solo CREATE INDEX, sin CONCURRENTLY, y solo si evitaría leer la mayor parte
  de una tabla. Si la consulta necesita casi todas las filas, o si ya existe un índice
  equivalente, devolvé null y explicá por qué un índice no ayuda.
- Basate solo en los números del plan.
"""

# Por debajo de esto un índice nuevo cuesta más (espacio y escrituras) de lo que ahorra
UMBRAL_LENTA_MS = 100

CAMPOS_DE_FILTRO = ("Index Cond", "Hash Cond", "Merge Cond", "Filter")


@dataclass(frozen=True)
class Paso:
    nivel: int
    operacion: str
    tabla: str | None
    indice: str | None
    filas: int
    filas_estimadas: int
    ms: float
    condicion: str | None


@dataclass(frozen=True)
class Analisis:
    pasos: list[Paso]
    total_ms: float
    explicacion: str
    indice_sql: str | None


class _RespuestaIA(BaseModel):
    explanation: str
    index_sql: str | None = None


def analizar(sql: str, pregunta: str | None, engine: Engine, auditar: Auditor) -> Analisis:
    """EXPLAIN ANALYZE ejecuta la consulta: lleva los mismos controles que cualquier otra."""
    nombres = [t.nombre for t in leer_esquema(engine)]
    etiqueta = "[Plan]" + (f" {pregunta}" if pregunta else "")
    try:
        validado = validar_consulta(sql, nombres)
    except SQLNoPermitido as error:
        auditar(Registro(etiqueta, "rechazada", sql=sql, error=str(error)))
        raise
    try:
        plan = _pedir_plan(validado, engine, get_settings().query_timeout_seconds)
    except DBAPIError as error:
        codigo = getattr(error.orig, "sqlstate", None) or ""
        if not codigo or codigo.startswith("08"):
            raise
        auditar(Registro(etiqueta, "error", sql=validado,
                         error=f"{codigo}: {error.orig.diag.message_primary}"))
        raise ErrorConsulta("La base no pudo analizar la consulta.", validado) from error
    total = plan["Planning Time"] + plan["Execution Time"]
    auditar(Registro(etiqueta, "ejecutada", sql=validado, duracion_ms=round(total), filas=0))

    pasos = leer_pasos(plan["Plan"])
    respuesta = _interpretar(completar([
        {"role": "system", "content": INSTRUCCIONES.replace(
            "{umbral}", str(UMBRAL_LENTA_MS))},
        {"role": "user", "content": f"Consulta:\n{validado}\n\nPlan ({total:.0f} ms):\n"
                                    f"{_como_texto(pasos)}\n\nÍndices:\n"
                                    f"{describir_indices(engine, nombres)}"},
    ]))
    sugerido = respuesta.index_sql if total >= UMBRAL_LENTA_MS else None
    return Analisis(pasos, total, respuesta.explanation, _validar_indice(sugerido, nombres))


def _pedir_plan(sql: str, engine: Engine, segundos: int) -> dict[str, Any]:
    with engine.connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        conn.execute(text("SELECT set_config('statement_timeout', :t, true)"),
                     {"t": str(segundos * 1000)})
        [[plan]] = conn.execution_options(no_parameters=True).exec_driver_sql(
            f"EXPLAIN (ANALYZE, FORMAT JSON) {sql}").all()
    return plan[0]


def leer_pasos(nodo: dict[str, Any], nivel: int = 0, procesos: int = 1) -> list[Paso]:
    """PostgreSQL da filas y tiempo por vuelta: acá se llevan al total del paso."""
    vueltas = nodo.get("Actual Loops", 1)
    paso = Paso(
        nivel=nivel,
        operacion=nodo["Node Type"],
        tabla=nodo.get("Relation Name"),
        indice=nodo.get("Index Name"),
        filas=round(nodo.get("Actual Rows", 0) * vueltas),
        filas_estimadas=round(nodo["Plan Rows"] * max(vueltas, 1)),
        # Los procesos paralelos trabajan a la vez: sus tiempos no se suman
        ms=round(nodo.get("Actual Total Time", 0) * vueltas / procesos, 1),
        condicion=next((nodo[c] for c in CAMPOS_DE_FILTRO if c in nodo), None),
    )
    if "Workers Launched" in nodo:
        procesos = nodo["Workers Launched"] + 1
    hijos = [p for hijo in nodo.get("Plans", []) for p in leer_pasos(hijo, nivel + 1, procesos)]
    return [paso, *hijos]


def _como_texto(pasos: list[Paso]) -> str:
    return "\n".join(
        f"{'  ' * p.nivel}{p.operacion}"
        + (f" en {p.tabla}" if p.tabla else "")
        + (f" con {p.indice}" if p.indice else "")
        + f" | filas: {p.filas} (estimadas {p.filas_estimadas}) | {p.ms} ms"
        + (f" | {p.condicion}" if p.condicion else "")
        for p in pasos)


def _interpretar(respuesta: str) -> _RespuestaIA:
    objeto = re.search(r"\{.*\}", respuesta, re.DOTALL)
    try:
        return _RespuestaIA.model_validate_json(objeto.group(0) if objeto else "")
    except ValidationError as error:
        raise ErrorIA("La IA no devolvió un análisis válido. Probá de nuevo.") from error


def _validar_indice(sql: str | None, nombres: list[str]) -> str | None:
    """Solo se sugiere lo que el modo administrador aceptaría."""
    if not sql:
        return None
    try:
        operacion = validar_administrador(sql, nombres)
    except SQLNoPermitido:
        logger.warning("Se descartó una sugerencia de índice no válida")
        return None
    return operacion.sql if operacion.sql.upper().startswith("CREATE INDEX") else None
