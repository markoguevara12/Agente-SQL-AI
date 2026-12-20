"""Estimación de impacto y ejecución del modo administrador."""

import time
from dataclasses import dataclass

from sqlalchemy import Connection, Engine, inspect, text
from sqlglot import exp, parse_one

from app.db.bases import Base
from app.db.executor import ejecutar_consulta
from app.security.admin_validator import Operacion
from app.security.validator import validar_consulta

ESPERA_BLOQUEO_SEGUNDOS = 5
ACCIONES_EN_CADENA = {"CASCADE", "SET NULL", "SET DEFAULT"}


class CambioElImpacto(Exception):
    """Afectaría otra cantidad de filas que la que se aprobó. No se aplicó nada."""

    def __init__(self, filas: int):
        super().__init__(filas)
        self.filas = filas


@dataclass(frozen=True)
class Impacto:
    filas: int | None  # None: no se puede saber de antemano
    exacto: bool
    total_tabla: int | None
    # Otras tablas que cambian solas por sus llaves foráneas (ON DELETE CASCADE y similares)
    en_cadena: tuple[str, ...] = ()

    @property
    def toda_la_tabla(self) -> bool:
        return self.exacto and bool(self.filas) and self.filas == self.total_tabla


def _limitar(conn: Connection, segundos: int) -> None:
    conn.execute(
        text("SELECT set_config('statement_timeout', :t, true),"
             " set_config('lock_timeout', :b, true)"),
        {"t": str(segundos * 1000), "b": str(ESPERA_BLOQUEO_SEGUNDOS * 1000)})


def estimar_impacto(
    operacion: Operacion, lectura: Base, admin: Engine, segundos: int
) -> Impacto:
    """Nunca ejecuta la operación: cuenta con un SELECT o le pide el plan a la base."""

    def contar(tabla: exp.Table, filtro: exp.Where | None = None) -> int:
        consulta = exp.select("count(*)").from_(tabla.copy())
        if filtro:
            consulta.set("where", filtro.copy())
        sql = validar_consulta(consulta.sql("postgres"), operacion.tablas)
        return ejecutar_consulta(lectura, sql, 1, segundos).filas[0][0]

    if operacion.tipo in ("lectura", "mantenimiento"):
        return Impacto(None, False, None)
    raiz = parse_one(operacion.sql, read="postgres")
    existentes = [t for t in operacion.objetivos if t.lower() in operacion.tablas]
    total = sum(contar(exp.to_table(t)) for t in existentes) if existentes else None

    if operacion.tipo == "estructura":
        vacia = isinstance(raiz, exp.TruncateTable) or (
            isinstance(raiz, exp.Drop) and raiz.kind == "TABLE")
        return Impacto(total if vacia else None, vacia, total)

    # El plan también avisa ahora, y no después de aprobar, si hay un nombre mal escrito
    estimadas = _filas_segun_plan(operacion.sql, admin, segundos)
    en_cadena = _tablas_en_cadena(raiz, operacion.objetivos[0].lower(), lectura.engine)
    simple = isinstance(raiz, (exp.Update, exp.Delete)) and not any(
        raiz.args.get(a) for a in ("from_", "using", "with_"))
    if simple:
        return Impacto(contar(raiz.this, raiz.args.get("where")), True, total, en_cadena)
    return Impacto(estimadas, False, total, en_cadena)


def _filas_segun_plan(sql: str, admin: Engine, segundos: int) -> int | None:
    with admin.connect() as conn:
        conn.execute(text("SET TRANSACTION READ ONLY"))
        _limitar(conn, segundos)
        [[plan]] = conn.execution_options(no_parameters=True).exec_driver_sql(
            f"EXPLAIN (FORMAT JSON) {sql}").all()
    # El nodo raíz es la escritura y siempre estima 0 filas: las que toca están en su hijo
    hijos = plan[0]["Plan"].get("Plans", [])
    return hijos[0]["Plan Rows"] if hijos else plan[0]["Plan"]["Plan Rows"]


def _tablas_en_cadena(raiz: exp.Expression, tabla: str, engine: Engine) -> tuple[str, ...]:
    if isinstance(raiz, exp.Insert):
        return ()
    opciones = ("onupdate",) if isinstance(raiz, exp.Update) else ("ondelete",)
    if isinstance(raiz, exp.Merge):
        opciones = ("ondelete", "onupdate")
    inspector = inspect(engine)
    llaves = [(origen, f) for origen in inspector.get_table_names()
              for f in inspector.get_foreign_keys(origen)]
    encontradas: set[str] = set()
    por_revisar = [tabla]
    while por_revisar:
        actual = por_revisar.pop()
        for origen, llave in llaves:
            acciones = {(llave["options"].get(o) or "").upper() for o in opciones}
            if (llave["referred_table"] == actual and acciones & ACCIONES_EN_CADENA
                    and origen not in encontradas):
                encontradas.add(origen)
                por_revisar.append(origen)
    return tuple(sorted(encontradas))


class NoReversible(Exception):
    """En la demo, lo que no se puede deshacer dentro de una transacción no se ejecuta."""


@dataclass(frozen=True)
class Reversion:
    """La demo: se ejecuta, se cuentan las filas y se deshace. Nunca hay COMMIT."""

    segundos: int
    espera_bloqueo: int
    inactividad: int


def ejecutar_y_revertir(
    operacion: Operacion, admin: Engine, reversion: Reversion
) -> tuple[int | None, int]:
    if operacion.tipo == "mantenimiento":
        raise NoReversible("En la demo, esta operación no se ejecuta: no se puede revertir "
                           "dentro de una transacción. Queda solo como propuesta.")
    inicio = time.perf_counter()
    filas = None
    with admin.connect() as conn:
        transaccion = conn.begin()
        try:
            # Locales a la transacción: tiempo corto, y si queda abierta, la base la corta
            conn.execute(text(
                "SELECT set_config('statement_timeout', :t, true),"
                " set_config('lock_timeout', :b, true),"
                " set_config('idle_in_transaction_session_timeout', :i, true)"),
                {"t": str(reversion.segundos * 1000), "b": str(reversion.espera_bloqueo * 1000),
                 "i": str(reversion.inactividad * 1000)})
            cursor = conn.execution_options(no_parameters=True).exec_driver_sql(operacion.sql)
            if operacion.tipo == "datos":
                filas = cursor.rowcount
        finally:
            transaccion.rollback()
    return filas, round((time.perf_counter() - inicio) * 1000)


def ejecutar_operacion(
    operacion: Operacion, impacto: Impacto, admin: Engine, segundos: int
) -> tuple[int | None, int]:
    """Devuelve las filas afectadas y la duración en ms. Si falla, no queda nada aplicado."""
    inicio = time.perf_counter()
    filas = None
    if operacion.tipo == "mantenimiento":
        # VACUUM no admite transacciones
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.exec_driver_sql(f"SET statement_timeout = {segundos * 1000}")
            conn.exec_driver_sql(f"SET lock_timeout = {ESPERA_BLOQUEO_SEGUNDOS * 1000}")
            conn.exec_driver_sql(operacion.sql)
    else:
        with admin.begin() as conn:
            _limitar(conn, segundos)
            cursor = conn.execution_options(no_parameters=True).exec_driver_sql(operacion.sql)
            if operacion.tipo == "datos":
                filas = cursor.rowcount
                if impacto.exacto and filas != impacto.filas:
                    raise CambioElImpacto(filas)  # sale del begin: deshace todo
    return filas, round((time.perf_counter() - inicio) * 1000)
