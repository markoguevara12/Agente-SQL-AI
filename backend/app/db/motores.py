"""Lo que cambia de un motor a otro: conexión, límites, errores y reglas para la IA."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

import oracledb
from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

# Los textos largos de Oracle (CLOB) llegan como texto y no como un objeto a leer aparte
oracledb.defaults.fetch_lobs = False

SEGUNDOS_PARA_CONECTAR = 3
LOCALES = {"127.0.0.1", "localhost", "::1"}

TipoFallo = Literal["conexion", "tiempo", "sintaxis", "otro"]


@dataclass(frozen=True)
class Fallo:
    tipo: TipoFallo
    codigo: str
    # Mensaje de la base. Puede citar datos de las tablas, salvo en los de sintaxis.
    detalle: str


@dataclass(frozen=True)
class Motor:
    etiqueta: str
    controlador: str
    dialecto: str  # el nombre que usa sqlglot
    esquema_predeterminado: str | None
    limitar: Callable[[Connection, int], None]
    leer_fallo: Callable[[Any], Fallo]
    reglas: str
    opciones: dict[str, Any] = field(default_factory=dict)


# --- Límites: transacción de solo lectura y tiempo máximo ------------------------------


def _limitar_postgresql(conn: Connection, segundos: int) -> None:
    conn.execute(text("SET TRANSACTION READ ONLY"))
    conn.execute(text("SELECT set_config('statement_timeout', :ms, true)"),
                 {"ms": str(segundos * 1000)})


def _limitar_oracle(conn: Connection, segundos: int) -> None:
    conn.connection.driver_connection.call_timeout = segundos * 1000
    conn.execute(text("SET TRANSACTION READ ONLY"))


def _limitar_mysql(conn: Connection, segundos: int) -> None:
    conn.execute(text("SET TRANSACTION READ ONLY"))
    conn.execute(text(f"SET SESSION max_execution_time = {segundos * 1000}"))


def _limitar_sqlserver(conn: Connection, segundos: int) -> None:
    # No tiene transacciones de solo lectura: ahí protegen los permisos del usuario
    conn.connection.driver_connection.timeout = segundos


# --- Errores ---------------------------------------------------------------------------


def _fallo_postgresql(original: Any) -> Fallo:
    codigo = getattr(original, "sqlstate", None) or ""
    if not codigo or codigo.startswith("08"):
        return Fallo("conexion", codigo, str(original))
    detalle = original.diag.message_primary
    if codigo == "57014":
        return Fallo("tiempo", codigo, detalle)
    # 42 es sintaxis y nombres, salvo 42501, que es falta de permiso
    return Fallo("sintaxis" if codigo.startswith("42") and codigo != "42501" else "otro",
                 codigo, detalle)


def _fallo_oracle(original: Any) -> Fallo:
    error = original.args[0] if original.args else original
    codigo = getattr(error, "full_code", "") or ""
    detalle = str(error).splitlines()[0]
    if codigo in ("DPY-4024", "DPI-1067", "ORA-03156"):
        return Fallo("tiempo", codigo, detalle)
    # ORA-009xx es sintaxis y nombres. El resto puede citar valores (ORA-01722)
    if re.fullmatch(r"ORA-00(9\d\d)|ORA-0(1747|2000|30(48|49|50))", codigo):
        return Fallo("sintaxis", codigo, detalle)
    if not codigo or codigo.startswith(("DPY-", "DPI-", "ORA-12", "ORA-01017", "ORA-03113",
                                        "ORA-28000", "ORA-28001")):
        return Fallo("conexion", codigo, detalle)
    return Fallo("otro", codigo, detalle)


SINTAXIS_MYSQL = {1052, 1054, 1055, 1056, 1060, 1064, 1066, 1109, 1111, 1140, 1146, 1222, 1241,
                  1247, 1248, 1305, 1582, 1583, 3065, 3029}


def _fallo_mysql(original: Any) -> Fallo:
    numero = original.args[0] if original.args and isinstance(original.args[0], int) else 0
    detalle = str(original.args[1]) if len(original.args) > 1 else str(original)
    if numero == 3024:
        return Fallo("tiempo", str(numero), detalle)
    if numero in SINTAXIS_MYSQL:
        return Fallo("sintaxis", str(numero), detalle)
    es_conexion = numero in (0, 1040, 1044, 1045, 1049, 1053, 1129, 1130) or 2000 <= numero < 3000
    return Fallo("conexion" if es_conexion else "otro", str(numero), detalle)


# Con el mismo SQLSTATE (42000) llegan sintaxis y permisos: hace falta el número propio
SINTAXIS_SQLSERVER = {102, 104, 105, 107, 108, 116, 120, 130, 144, 145, 147, 156, 164, 174, 178,
                      195, 205, 206, 207, 208, 209, 306, 319, 402, 1033, 4104, 4108, 4112, 4145,
                      8114, 8116, 8117, 8120, 8127, 8155, 8156, 8158, 8161}


def _fallo_sqlserver(original: Any) -> Fallo:
    estado = str(original.args[0]) if original.args else ""
    mensaje = str(original.args[1]) if len(original.args) > 1 else str(original)
    numeros = re.findall(r"\((\d+)\)", mensaje)
    numero = int(numeros[0]) if numeros else 0
    detalle = re.sub(r"\[[^\]]*\]", "", mensaje.split(f"({numero})")[0]).strip()
    codigo = f"{estado}/{numero}"
    if estado == "HYT00" or "timeout" in mensaje.lower() and estado == "HY000":
        return Fallo("tiempo", codigo, detalle)
    if numero in SINTAXIS_SQLSERVER:
        return Fallo("sintaxis", codigo, detalle)
    es_conexion = estado.startswith("08") or estado in ("", "28000", "IM002", "HYT01")
    return Fallo("conexion" if es_conexion else "otro", codigo, detalle)


# --- Motores ---------------------------------------------------------------------------

MOTORES = {
    "postgresql": Motor(
        etiqueta="PostgreSQL",
        controlador="postgresql+psycopg",
        dialecto="postgres",
        esquema_predeterminado="public",
        limitar=_limitar_postgresql,
        leer_fallo=_fallo_postgresql,
        opciones={"connect_timeout": SEGUNDOS_PARA_CONECTAR},
        reglas="""\
- Para fechas relativas usá CURRENT_DATE.
- Para el texto YYYY-MM usá to_char(fecha, 'YYYY-MM').
- Para limitar filas usá LIMIT.""",
    ),
    "oracle": Motor(
        etiqueta="Oracle",
        controlador="oracle+oracledb",
        dialecto="oracle",
        esquema_predeterminado=None,
        limitar=_limitar_oracle,
        leer_fallo=_fallo_oracle,
        opciones={"tcp_connect_timeout": SEGUNDOS_PARA_CONECTAR, "retry_count": 0},
        reglas="""\
- Para fechas relativas usá TRUNC(SYSDATE) y ADD_MONTHS. Restar dos DATE da días, pero restar
  un TIMESTAMP da un intervalo: convertilo antes con CAST(fecha AS DATE).
- Para el texto YYYY-MM usá TO_CHAR(fecha, 'YYYY-MM').
- Para limitar filas usá FETCH FIRST n ROWS ONLY, nunca LIMIT ni ROWNUM.
- No uses AS para el alias de una tabla, ni alias de columna en GROUP BY.
- Los textos distinguen mayúsculas y tildes.""",
    ),
    "mysql": Motor(
        etiqueta="MySQL 8",
        controlador="mysql+pymysql",
        dialecto="mysql",
        esquema_predeterminado=None,
        limitar=_limitar_mysql,
        leer_fallo=_fallo_mysql,
        opciones={"connect_timeout": SEGUNDOS_PARA_CONECTAR, "charset": "utf8mb4"},
        reglas="""\
- Para fechas relativas usá CURDATE() con DATE_SUB o DATE_ADD, y DATEDIFF para contar días.
- Para el texto YYYY-MM usá DATE_FORMAT(fecha, '%Y-%m').
- Para limitar filas usá LIMIT.
- No existen FULL JOIN ni FILTER: usá SUM(CASE WHEN ... THEN ... ELSE 0 END).""",
    ),
    "sqlserver": Motor(
        etiqueta="SQL Server (T-SQL)",
        controlador="mssql+pyodbc",
        dialecto="tsql",
        esquema_predeterminado="dbo",
        limitar=_limitar_sqlserver,
        leer_fallo=_fallo_sqlserver,
        opciones={"timeout": SEGUNDOS_PARA_CONECTAR},
        reglas="""\
- Para fechas relativas usá CAST(GETDATE() AS date) con DATEADD y DATEDIFF.
- Para el texto YYYY-MM usá CONVERT(varchar(7), fecha, 120).
- Para limitar filas usá SELECT TOP n, nunca LIMIT.
- No pongas ORDER BY en subconsultas ni en CTE, salvo con TOP.
- No uses alias de columna en GROUP BY ni en WHERE: repetí la expresión.
- Al dividir enteros multiplicá antes por 1.0: la división entre enteros descarta decimales.""",
    ),
}


def motor(clave: str) -> Motor:
    return MOTORES[clave]


def clasificar(clave_motor: str, error: DBAPIError) -> Fallo:
    return MOTORES[clave_motor].leer_fallo(error.orig)
