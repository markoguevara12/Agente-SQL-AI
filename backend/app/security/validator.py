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
    exp.Execute,
    # Variables de sesión (@@version, @x) y secuencias
    exp.Parameter,
    exp.SessionParameter,
    exp.NextValueFor,
)

# Las pistas al optimizador no cambian el resultado, pero pueden quitar los límites
# (SET_VAR en MySQL) o bloquear tablas (TABLOCKX en SQL Server). Se quitan sin avisar.
PISTAS = (exp.Hint, exp.WithTableHint)

# Funciones que actúan sobre el servidor, leen archivos o ejecutan SQL armado en un texto
PREFIJOS_PROHIBIDOS = ("pg_", "lo_", "dblink", "query_to_", "cursor_to_", "table_to_",
                       "schema_to_", "database_to_")
FUNCIONES_PROHIBIDAS = {"set_config", "current_setting", "nextval", "setval",
                        "repeat", "space"}  # pueden armar textos de 1 GB

# sqlglot marca como anónima toda función que no conoce. De esas, solo pasan estas.
ANONIMAS_PERMITIDAS = {
    "age", "btrim", "clock_timestamp", "cume_dist", "date_bin", "div", "format",
    "isfinite", "justify_days", "justify_hours", "justify_interval", "make_date",
    "make_interval", "make_timestamp", "mode", "num_nonnulls", "num_nulls",
    "percent_rank", "quote_literal", "regexp_count", "regexp_match", "scale",
    "statement_timestamp", "timeofday", "to_number", "transaction_timestamp",
    "trim_scale", "unaccent", "width_bucket",
}

LARGO_MAXIMO_TEXTO = 200


# Las que solo existen en cada motor. PostgreSQL usa las de arriba.
ANONIMAS_POR_DIALECTO = {
    "postgres": ANONIMAS_PERMITIDAS,
    "oracle": {"numtodsinterval", "numtoyminterval", "ratio_to_report", "percent_rank",
               "cume_dist", "to_dsinterval", "to_yminterval", "regexp_count", "width_bucket",
               "nls_upper", "nls_lower", "nlssort", "new_time", "sys_extract_utc"},
    "mysql": {"now", "field", "period_diff", "period_add", "makedate", "maketime", "adddate",
              "subdate", "percent_rank", "cume_dist", "elt", "find_in_set", "yearweek",
              "weekofyear", "to_days", "from_days", "sysdate", "locate", "any_value", "strcmp",
              "regexp_substr"},
    "tsql": {"choose", "datediff_big", "percent_rank", "cume_dist", "patindex", "stuff", "str",
             "datetimefromparts", "datetime2fromparts", "isnumeric", "try_parse", "stdevp",
             "varp", "quotename"},
}


def validar_funcion(nodo: exp.Func, dialecto: str = "postgres") -> None:
    anonima = isinstance(nodo, (exp.Anonymous, exp.AnonymousAggFunc))
    nombre = (nodo.name if anonima else nodo.sql_name()).lower()
    if (
        nombre in FUNCIONES_PROHIBIDAS
        or nombre.startswith(PREFIJOS_PROHIBIDOS)
        or (anonima and nombre not in ANONIMAS_POR_DIALECTO[dialecto])
    ):
        raise SQLNoPermitido(f"La función {nombre} no está permitida.")
    if isinstance(nodo, exp.Pad):
        largo = nodo.expression
        if not (isinstance(largo, exp.Literal) and largo.is_int
                and int(largo.this) <= LARGO_MAXIMO_TEXTO):
            raise SQLNoPermitido("El relleno de texto pedido es demasiado largo.")


def validar_tabla(
    nodo: exp.Table, permitidas: set[str], esquemas: Collection[str] = ("", "public")
) -> None:
    if isinstance(nodo.this, exp.Func):
        return  # función usada como tabla: la revisa validar_funcion
    nombre = nodo.name.lower()
    # Todo el catálogo de PostgreSQL empieza con pg_. Se rechaza aunque una CTE use
    # ese nombre, porque dentro de la propia CTE apuntaría a la tabla real.
    if (
        nodo.catalog
        or nodo.db.lower() not in esquemas
        or not isinstance(nodo.this, exp.Identifier)  # servidor.base.esquema.tabla
        or "@" in nombre  # enlace de Oracle a otra base
        or nombre.startswith("pg_")
        or nombre not in permitidas
    ):
        raise SQLNoPermitido(f"La tabla {nodo.sql(comments=False)} no está disponible.")


def validar_consulta(
    sql: str, tablas: Collection[str], dialecto: str = "postgres",
    esquemas: Collection[str] = ("", "public"),
) -> str:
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

    for pista in list(arbol.find_all(*PISTAS)):
        pista.pop()
    permitidas = {t.lower() for t in tablas}
    if dialecto == "oracle":
        permitidas.add("dual")
    permitidas |= {cte.alias.lower() for cte in arbol.find_all(exp.CTE)}
    for nodo in arbol.walk():
        # Select y las uniones también pueden heredar de estas clases
        if isinstance(nodo, NODOS_PROHIBIDOS) and not isinstance(nodo, exp.Query):
            raise SQLNoPermitido("La consulta incluye una operación que no es de lectura.")
        if isinstance(nodo, exp.Func):
            validar_funcion(nodo, dialecto)
        elif isinstance(nodo, exp.Table):
            validar_tabla(nodo, permitidas, esquemas)
        elif (isinstance(nodo, exp.Column) and dialecto == "oracle"
              and nodo.name.lower() in ("nextval", "currval")):
            raise SQLNoPermitido("No se permite usar secuencias.")

    return arbol.sql(dialect=dialecto, comments=False, pretty=True)
