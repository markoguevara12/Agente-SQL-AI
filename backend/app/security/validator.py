"""Validación del SQL en modo consulta.

Una sola sentencia SELECT, sobre tablas del esquema y con funciones conocidas.
La última barrera siempre es el usuario de solo lectura.
"""

from collections.abc import Collection

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError


class SQLNoPermitido(Exception):
    """El mensaje se le muestra al usuario."""


# Un SELECT puede esconder escritura: CTE con DELETE, SELECT INTO, FOR UPDATE...
NODOS_PROHIBIDOS = (
    exp.DML,
    exp.DDL,
    exp.Merge,
    exp.Drop,
    exp.Alter,
    exp.TruncateTable,
    exp.Grant,
    exp.Command,
    exp.Copy,
    exp.Set,
    exp.Into,
    exp.Lock,
)

# Funciones que actúan sobre el servidor, leen archivos o ejecutan SQL armado en un texto
PREFIJOS_PROHIBIDOS = ("pg_", "lo_", "dblink", "query_to_", "cursor_to_", "table_to_",
                       "schema_to_", "database_to_")
FUNCIONES_PROHIBIDAS = {"set_config", "current_setting", "nextval", "setval",
                        "repeat"}  # repeat puede armar textos de 1 GB

# sqlglot marca como anónima toda función que no conoce. De esas, solo pasan estas.
ANONIMAS_PERMITIDAS = {
    "age", "btrim", "clock_timestamp", "cume_dist", "date_bin", "div", "format",
    "isfinite", "justify_days", "justify_hours", "justify_interval", "make_date",
    "make_interval", "make_timestamp", "mode", "num_nonnulls", "num_nulls",
    "percent_rank", "quote_literal", "regexp_count", "regexp_match", "scale",
    "statement_timestamp", "timeofday", "to_number", "transaction_timestamp",
    "trim_scale", "unaccent", "width_bucket",
}

LARGO_MAXIMO_RELLENO = 200


def _validar_funcion(nodo: exp.Func) -> None:
    anonima = isinstance(nodo, (exp.Anonymous, exp.AnonymousAggFunc))
    nombre = (nodo.name if anonima else nodo.sql_name()).lower()
    if (
        nombre in FUNCIONES_PROHIBIDAS
        or nombre.startswith(PREFIJOS_PROHIBIDOS)
        or (anonima and nombre not in ANONIMAS_PERMITIDAS)
    ):
        raise SQLNoPermitido(f"La función {nombre} no está permitida.")
    if isinstance(nodo, exp.Pad):
        largo = nodo.expression
        if not (isinstance(largo, exp.Literal) and largo.is_int
                and int(largo.this) <= LARGO_MAXIMO_RELLENO):
            raise SQLNoPermitido("El relleno de texto pedido es demasiado largo.")


def _validar_tabla(nodo: exp.Table, permitidas: set[str]) -> None:
    if isinstance(nodo.this, exp.Func):
        return  # función usada como tabla: la revisa _validar_funcion
    nombre = nodo.name.lower()
    # Todo el catálogo de PostgreSQL empieza con pg_. Se rechaza aunque una CTE use
    # ese nombre, porque dentro de la propia CTE apuntaría a la tabla real.
    if (
        nodo.catalog
        or nodo.db.lower() not in ("", "public")
        or nombre.startswith("pg_")
        or nombre not in permitidas
    ):
        raise SQLNoPermitido(f"La tabla {nodo.sql(comments=False)} no está disponible.")


def validar_consulta(sql: str, tablas: Collection[str], dialecto: str = "postgres") -> str:
    """Devuelve el SQL a ejecutar, regenerado desde el árbol que se validó.

    Así lo que corre es exactamente lo que se revisó, sin comentarios.
    """
    try:
        sentencias = [s for s in sqlglot.parse(sql, read=dialecto) if s is not None]
    except (SqlglotError, RecursionError) as error:
        raise SQLNoPermitido("No se pudo interpretar el SQL generado.") from error

    if len(sentencias) != 1:
        raise SQLNoPermitido("Solo se permite una sentencia por consulta.")
    arbol = sentencias[0]
    if not isinstance(arbol, (exp.Select, exp.SetOperation)):
        raise SQLNoPermitido("En modo consulta solo se permiten sentencias SELECT.")

    permitidas = {t.lower() for t in tablas}
    permitidas |= {cte.alias.lower() for cte in arbol.find_all(exp.CTE)}
    for nodo in arbol.walk():
        # Select y las uniones también pueden heredar de estas clases
        if isinstance(nodo, NODOS_PROHIBIDOS) and not isinstance(nodo, exp.Query):
            raise SQLNoPermitido("La consulta incluye una operación que no es de lectura.")
        if isinstance(nodo, exp.Func):
            _validar_funcion(nodo)
        elif isinstance(nodo, exp.Table):
            _validar_tabla(nodo, permitidas)

    return arbol.sql(dialect=dialecto, comments=False, pretty=True)
