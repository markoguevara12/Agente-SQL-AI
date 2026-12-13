"""Validación del SQL en modo administrador.

Lista cerrada de operaciones, de a una por vez y solo sobre el esquema public. Quedan
afuera permisos, roles, funciones, triggers y CASCADE, que borraría más de lo que se
le muestra a quien aprueba.
"""

import re
from collections.abc import Collection
from dataclasses import dataclass
from typing import Literal

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

from app.security.validator import (
    SQLNoPermitido, validar_consulta, validar_funcion, validar_tabla,
)

Tipo = Literal["lectura", "datos", "estructura", "mantenimiento"]


@dataclass(frozen=True)
class Operacion:
    sql: str
    tipo: Tipo
    # Lo que la operación modifica. Es también lo que se escribe para confirmar.
    objetivos: tuple[str, ...]
    # Todas las tablas que menciona
    tablas: tuple[str, ...]
    # Por qué hay que confirmar por escrito, o None si no hace falta
    riesgo: str | None = None


# sqlglot no analiza VACUUM ni REINDEX
MANTENIMIENTO = re.compile(
    r"(ANALYZE|VACUUM|VACUUM\s+ANALYZE|REINDEX\s+TABLE)\s+(?:public\.)?(\w+)\s*;?", re.IGNORECASE)

PROHIBIDOS = (exp.Grant, exp.Revoke, exp.Command, exp.Copy, exp.Set, exp.Into, exp.Lock)
OPERACIONES = (exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop, exp.Alter,
               exp.TruncateTable)
CAMBIOS_DE_TABLA = (exp.ColumnDef, exp.Drop, exp.AlterColumn, exp.AddConstraint, exp.AlterRename,
                    exp.RenameColumn)
OBJETOS = {"TABLE", "INDEX", "VIEW"}


def validar_administrador(
    sql: str, tablas: Collection[str], dialecto: str = "postgres"
) -> Operacion:
    if mantenimiento := MANTENIMIENTO.fullmatch(sql.strip()):
        comando = " ".join(mantenimiento[1].upper().split())
        tabla = mantenimiento[2].lower()
        if tabla not in {t.lower() for t in tablas}:
            raise SQLNoPermitido(f"La tabla {tabla} no está disponible.")
        return Operacion(f"{comando} {tabla}", "mantenimiento", (tabla,), (tabla,))

    try:
        sentencias = [s for s in sqlglot.parse(sql, read=dialecto) if s is not None]
    except (SqlglotError, RecursionError) as error:
        raise SQLNoPermitido("No se pudo interpretar el SQL.") from error
    if len(sentencias) != 1:
        raise SQLNoPermitido("Solo se permite una sentencia por propuesta.")
    raiz = sentencias[0]

    if isinstance(raiz, (exp.Select, exp.SetOperation)):
        return Operacion(validar_consulta(sql, tablas, dialecto), "lectura", (),
                         _tablas_mencionadas(raiz, tablas))
    if not isinstance(raiz, OPERACIONES):
        raise SQLNoPermitido("Esa operación no está permitida en modo administrador.")

    _validar_nodos(raiz, tablas)
    tipo, objetivos, riesgo = _clasificar(raiz)
    return Operacion(raiz.sql(dialect=dialecto, comments=False, pretty=True), tipo, objetivos,
                     _tablas_mencionadas(raiz, tablas), riesgo)


def _validar_nodos(raiz: exp.Expression, tablas: Collection[str]) -> None:
    permitidas = {t.lower() for t in tablas}
    permitidas |= {cte.alias.lower() for cte in raiz.find_all(exp.CTE)}
    nuevas = {id(n) for n in _nombres_nuevos(raiz)}
    for nodo in raiz.walk():
        if isinstance(nodo, PROHIBIDOS):
            raise SQLNoPermitido("La sentencia incluye una operación que no está permitida.")
        if nodo.args.get("cascade") or str(nodo.args.get("option") or "").upper() == "CASCADE":
            raise SQLNoPermitido("CASCADE no está permitido: afectaría objetos que no se muestran. "
                                 "Proponé cada cambio por separado.")
        if nodo is not raiz and isinstance(nodo, OPERACIONES) and not _es_parte_de(nodo, raiz):
            raise SQLNoPermitido("Solo se permite una operación por propuesta.")
        if isinstance(nodo, exp.Func):
            validar_funcion(nodo)
        elif isinstance(nodo, exp.Table):
            # Un nombre nuevo no existe en el esquema, pero tampoco puede salir de public
            validar_tabla(nodo, permitidas | {nodo.name.lower()} if id(nodo) in nuevas
                          else permitidas)


def _es_parte_de(nodo: exp.Expression, raiz: exp.Expression) -> bool:
    """DROP COLUMN dentro de ALTER TABLE, y las acciones de WHEN dentro de MERGE."""
    if isinstance(raiz, exp.Alter):
        return isinstance(nodo, exp.Drop) and nodo.parent is raiz
    return isinstance(raiz, exp.Merge) and isinstance(nodo.parent, exp.When)


def _nombres_nuevos(raiz: exp.Expression) -> list[exp.Table]:
    """Tablas del árbol que son nombres de objetos que se crean, renombran o borran."""
    if isinstance(raiz, exp.Create) and raiz.kind != "INDEX":
        destino = raiz.this.this if isinstance(raiz.this, exp.Schema) else raiz.this
        return [destino]
    if isinstance(raiz, exp.Drop) and raiz.kind != "TABLE":
        return list(raiz.args["tables"])
    if isinstance(raiz, exp.Alter):
        return [a.this for a in raiz.args["actions"] if isinstance(a, exp.AlterRename)]
    return []


def _clasificar(raiz: exp.Expression) -> tuple[Tipo, tuple[str, ...], str | None]:
    if isinstance(raiz, exp.Insert):
        destino = raiz.this.this if isinstance(raiz.this, exp.Schema) else raiz.this
        conflicto = raiz.args.get("conflict")
        pisa = conflicto is not None and bool(conflicto.expressions)
        return "datos", (destino.name,), "Puede pisar filas que ya existen." if pisa else None
    if isinstance(raiz, exp.Update):
        sin_filtro = not raiz.args.get("where")
        return "datos", (raiz.this.name,), (
            "Cambia todas las filas de la tabla." if sin_filtro else None)
    if isinstance(raiz, exp.Delete):
        if not isinstance(raiz.this, exp.Table):
            raise SQLNoPermitido("El DELETE tiene que indicar una tabla.")
        return "datos", (raiz.this.name,), "Borra filas y no se puede deshacer."
    if isinstance(raiz, exp.Merge):
        return "datos", (raiz.this.name,), "Puede insertar, cambiar y borrar filas a la vez."
    if isinstance(raiz, exp.TruncateTable):
        return "estructura", tuple(t.name for t in raiz.expressions), (
            "Vacía la tabla completa y no se puede deshacer.")
    if isinstance(raiz, exp.Drop):
        if raiz.kind not in OBJETOS:
            raise SQLNoPermitido("Solo se pueden borrar tablas, índices y vistas.")
        return "estructura", tuple(t.name for t in raiz.args["tables"]), (
            "Elimina el objeto y no se puede deshacer.")
    if isinstance(raiz, exp.Alter):
        return _clasificar_alter(raiz)
    return _clasificar_create(raiz)


def _clasificar_alter(raiz: exp.Alter) -> tuple[Tipo, tuple[str, ...], str | None]:
    acciones = raiz.args["actions"]
    if raiz.args.get("kind") != "TABLE" or not all(isinstance(a, CAMBIOS_DE_TABLA)
                                                   for a in acciones):
        raise SQLNoPermitido("Ese cambio de tabla no está permitido.")
    riesgo = None
    if any(isinstance(a, exp.Drop) for a in acciones):
        riesgo = "Elimina una columna o una restricción y no se puede deshacer."
    elif any(isinstance(a, exp.AlterColumn) and a.args.get("dtype") for a in acciones):
        riesgo = "Cambia el tipo de una columna: puede perder precisión o bloquear la tabla."
    elif any(isinstance(a, (exp.AlterRename, exp.RenameColumn)) for a in acciones):
        riesgo = "Cambia un nombre: lo que use el anterior deja de funcionar."
    return "estructura", (raiz.this.name,), riesgo


def _clasificar_create(raiz: exp.Create) -> tuple[Tipo, tuple[str, ...], str | None]:
    if raiz.kind not in OBJETOS or raiz.args.get("properties"):
        raise SQLNoPermitido("Solo se pueden crear tablas, índices y vistas simples.")
    if raiz.args.get("concurrently"):
        raise SQLNoPermitido("CREATE INDEX CONCURRENTLY no está permitido: usá CREATE INDEX.")
    if raiz.kind == "INDEX":
        return "estructura", (raiz.this.args["table"].name,), None
    [destino] = _nombres_nuevos(raiz)
    reemplaza = "Reemplaza la definición anterior." if raiz.args.get("replace") else None
    return "estructura", (destino.name,), reemplaza


def _tablas_mencionadas(raiz: exp.Expression, tablas: Collection[str]) -> tuple[str, ...]:
    conocidas = {t.lower() for t in tablas}
    return tuple(sorted({t.name.lower() for t in raiz.find_all(exp.Table)} & conocidas))
