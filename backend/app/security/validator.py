"""Validación mínima del SQL en modo consulta: una sola sentencia SELECT.

La etapa 3 la amplía. La última barrera siempre es el usuario de solo lectura.
"""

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
FUNCIONES_PROHIBIDAS = {"set_config", "current_setting", "nextval", "setval"}


def validar_consulta(sql: str, dialecto: str = "postgres") -> str:
    """Devuelve el SQL a ejecutar, regenerado desde el árbol que se validó.

    Así lo que corre es exactamente lo que se revisó, sin comentarios.
    """
    try:
        sentencias = [s for s in sqlglot.parse(sql, read=dialecto) if s is not None]
    except SqlglotError as error:
        raise SQLNoPermitido("No se pudo interpretar el SQL generado.") from error

    if len(sentencias) != 1:
        raise SQLNoPermitido("Solo se permite una sentencia por consulta.")
    arbol = sentencias[0]
    if not isinstance(arbol, (exp.Select, exp.SetOperation)):
        raise SQLNoPermitido("En modo consulta solo se permiten sentencias SELECT.")

    for nodo in arbol.walk():
        # Select y las uniones también pueden heredar de estas clases
        if isinstance(nodo, NODOS_PROHIBIDOS) and not isinstance(nodo, exp.Query):
            raise SQLNoPermitido("La consulta incluye una operación que no es de lectura.")
        if isinstance(nodo, exp.Func):
            nombre = (nodo.name if isinstance(nodo, exp.Anonymous) else nodo.sql_name()).lower()
            if nombre in FUNCIONES_PROHIBIDAS or nombre.startswith(PREFIJOS_PROHIBIDOS):
                raise SQLNoPermitido(f"La función {nombre} no está permitida.")

    return arbol.sql(dialect=dialecto, comments=False, pretty=True)
