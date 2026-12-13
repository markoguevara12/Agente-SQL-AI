"""Crea la base de prueba en Oracle, MySQL o SQL Server: tablas, usuario de lectura y datos.

Usa la clave del administrador de cada motor, que la API nunca lee.
"""

import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import oracledb
import pymysql
import pyodbc

ESQUEMAS = Path(__file__).resolve().parents[1] / "schema" / "otros_motores"
BASE = "pura_vida"
LECTOR = "agente_lectura"
MONTOS = {"salario", "precio", "costo", "total", "monto", "precio_unitario"}

Env = dict[str, str | None]


def _oracle_como(env: Env, usuario: str) -> oracledb.Connection:
    return oracledb.connect(user=usuario, password=env["ORACLE_PASSWORD"], host="127.0.0.1",
                            port=1521, service_name="FREEPDB1")


def _oracle(env: Env, crear: bool):
    with _oracle_como(env, "system") as sistema, sistema.cursor() as cur:
        cur.execute("SELECT username FROM all_users WHERE username IN (:1, :2)",
                    [BASE.upper(), LECTOR.upper()])
        existentes = {fila[0] for fila in cur}
        if crear and BASE.upper() in existentes:
            cur.execute(f"DROP USER {BASE} CASCADE")
        if crear:
            cur.execute(f'CREATE USER {BASE} IDENTIFIED BY "{env["ORACLE_PASSWORD"]}" '
                        "DEFAULT TABLESPACE users QUOTA UNLIMITED ON users")
            cur.execute(f"GRANT CREATE SESSION, CREATE TABLE, CREATE SEQUENCE TO {BASE}")
        if LECTOR.upper() not in existentes:
            cur.execute(f'CREATE USER {LECTOR} IDENTIFIED BY "{env["ORACLE_READONLY_PASSWORD"]}"')
            cur.execute(f"GRANT CREATE SESSION TO {LECTOR}")
    return _oracle_como(env, BASE)


def _mysql(env: Env, crear: bool):
    conexion = pymysql.connect(host="127.0.0.1", user="root", charset="utf8mb4",
                               password=env["MYSQL_ROOT_PASSWORD"])
    with conexion.cursor() as cur:
        if crear:
            cur.execute(f"DROP DATABASE IF EXISTS {BASE}")
            cur.execute(f"CREATE DATABASE {BASE} CHARACTER SET utf8mb4")
        cur.execute(f"CREATE USER IF NOT EXISTS {LECTOR} IDENTIFIED BY %s",
                    [env["MYSQL_READONLY_PASSWORD"]])
        cur.execute(f"USE {BASE}")
    return conexion


def _sqlserver(env: Env, crear: bool):
    def conectar(base: str, **extra) -> pyodbc.Connection:
        # El certificado del contenedor es propio: solo se confía en él en esta máquina
        return pyodbc.connect(
            "DRIVER={ODBC Driver 18 for SQL Server};SERVER=127.0.0.1,1433;UID=sa;"
            f"DATABASE={base};PWD={{{env['MSSQL_SA_PASSWORD']}}};TrustServerCertificate=yes",
            **extra)

    maestro = conectar("master", autocommit=True)
    if crear:
        maestro.execute(f"IF DB_ID('{BASE}') IS NOT NULL BEGIN ALTER DATABASE {BASE} "
                        f"SET SINGLE_USER WITH ROLLBACK IMMEDIATE; DROP DATABASE {BASE} END")
        maestro.execute(f"CREATE DATABASE {BASE}")
        # Sin esto la carga llena el registro de transacciones
        maestro.execute(f"ALTER DATABASE {BASE} SET RECOVERY SIMPLE")
    clave = env["MSSQL_READONLY_PASSWORD"].replace("'", "''")
    maestro.execute(f"IF SUSER_ID('{LECTOR}') IS NULL "
                    f"CREATE LOGIN {LECTOR} WITH PASSWORD = '{clave}'")
    maestro.close()
    return conectar(BASE)


@dataclass(frozen=True)
class Motor:
    conectar: Callable
    marcador: Callable[[int], str]
    permisos: tuple[str, ...]  # {tabla} se repite por cada tabla
    estadisticas: str


MOTORES = {
    # READ en lugar de SELECT: no permite SELECT ... FOR UPDATE
    "oracle": Motor(_oracle, lambda i: f":{i}", (f"GRANT READ ON {{tabla}} TO {LECTOR}",),
                    f"BEGIN DBMS_STATS.GATHER_SCHEMA_STATS('{BASE.upper()}'); END;"),
    "mysql": Motor(_mysql, lambda i: "%s", (f"GRANT SELECT ON {BASE}.{{tabla}} TO {LECTOR}",),
                   "ANALYZE TABLE {tablas}"),
    "sqlserver": Motor(_sqlserver, lambda i: "?",
                       (f"CREATE USER {LECTOR} FOR LOGIN {LECTOR}",
                        f"GRANT SELECT ON SCHEMA::dbo TO {LECTOR}"),
                       "EXEC sp_updatestats"),
}


def _sentencias(motor: str) -> list[str]:
    texto = (ESQUEMAS / f"{motor}.sql").read_text(encoding="utf-8")
    sin_comentarios = "\n".join(linea.split("--")[0] for linea in texto.splitlines())
    return [s.strip() for s in sin_comentarios.split(";") if s.strip()]


@contextmanager
def _ids_propios(cur, motor: str, tabla: str, columnas: list[str]) -> Iterator[None]:
    """SQL Server solo acepta ids escritos a mano si se le avisa, de a una tabla."""
    avisar = motor == "sqlserver" and "id" in columnas
    if avisar:
        cur.execute(f"SET IDENTITY_INSERT {tabla} ON")
    yield
    if avisar:
        cur.execute(f"SET IDENTITY_INSERT {tabla} OFF")


def _insertar(cur, motor: str, tabla: str, columnas: list[str], filas: list[tuple]) -> None:
    montos = [i for i, c in enumerate(columnas) if c in MONTOS]
    if montos:
        convertidas = []
        for fila in filas:
            valores = list(fila)
            for i in montos:
                valores[i] = Decimal(valores[i])
            convertidas.append(tuple(valores))
        filas = convertidas
    marcadores = ", ".join(MOTORES[motor].marcador(i) for i in range(1, len(columnas) + 1))
    with _ids_propios(cur, motor, tabla, columnas):
        cur.executemany(
            f"INSERT INTO {tabla} ({', '.join(columnas)}) VALUES ({marcadores})", filas)


def _tiene_datos(motor: str, env: Env) -> bool:
    try:
        conexion = {"oracle": lambda: _oracle_como(env, BASE)}.get(
            motor, lambda: MOTORES[motor].conectar(env, crear=False))()
        with conexion, conexion.cursor() as cur:
            cur.execute("SELECT count(*) FROM ventas")
            return cur.fetchone()[0] > 0
    except (oracledb.Error, pymysql.Error, pyodbc.Error):
        return False  # todavía no existe la base o la tabla


def cargar(motor: str, env: Env, generador, columnas: dict[str, list[str]], reset: bool) -> None:
    if not reset and _tiene_datos(motor, env):
        sys.exit("La base ya tiene datos. Usá --reset para borrarlos y volver a cargar.")
    definicion = MOTORES[motor]
    conexion = definicion.conectar(env, crear=True)
    cur = conexion.cursor()
    if motor == "sqlserver":
        cur.fast_executemany = True
    for sentencia in _sentencias(motor):
        cur.execute(sentencia)
    conexion.commit()

    for tabla, filas in generador.dimensiones.items():
        _insertar(cur, motor, tabla, columnas[tabla], filas)
    cargadas = 0
    for lote in generador.lotes_ventas():
        for tabla, filas in lote.items():
            _insertar(cur, motor, tabla, columnas[tabla], filas)
        conexion.commit()
        cargadas += len(lote["ventas"])
        print(f"  ventas: {cargadas:,} / {generador.n_ventas:,}", flush=True)

    if motor == "oracle":
        for tabla, nombres in columnas.items():
            if "id" in nombres:
                cur.execute(f"ALTER TABLE {tabla} MODIFY id "
                            "GENERATED BY DEFAULT AS IDENTITY (START WITH LIMIT VALUE)")
    for permiso in definicion.permisos:
        for tabla in columnas if "{tabla}" in permiso else [""]:
            cur.execute(permiso.format(tabla=tabla))
    cur.execute(definicion.estadisticas.format(tablas=", ".join(columnas)))
    conexion.commit()
    conexion.close()
