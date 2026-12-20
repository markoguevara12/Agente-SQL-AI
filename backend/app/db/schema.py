"""Lectura del esquema desde el catálogo. Solo estructura, nunca datos."""

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import TypeVar

from sqlalchemy import Inspector, inspect, text
from sqlalchemy.exc import DBAPIError

from app.db.bases import Base
from app.db.descripciones import DescripcionTabla, cargar_descripciones

logger = logging.getLogger(__name__)
SIN_PERMISO = "42501"  # SQLSTATE de PostgreSQL


@dataclass(frozen=True)
class Columna:
    nombre: str
    tipo: str
    comentario: str | None


@dataclass(frozen=True)
class LlaveForanea:
    columnas: tuple[str, ...]
    tabla: str
    columnas_destino: tuple[str, ...]


@dataclass(frozen=True)
class Tabla:
    nombre: str
    comentario: str | None
    columnas: tuple[Columna, ...]
    llave_primaria: tuple[str, ...]
    foraneas: tuple[LlaveForanea, ...]
    restricciones: tuple[str, ...]


@lru_cache
def leer_esquema(base: Base) -> tuple[Tabla, ...]:
    """Se lee una vez por conexión. El modo administrador borra esta caché al ejecutar.

    Una consulta por tipo de dato para todas las tablas, no una por tabla: con una base lejana
    y cientos de tablas, la diferencia es de segundos a minutos.
    """
    inspector, esquema = inspect(base.engine), base.perfil.esquema
    descripciones = cargar_descripciones(base.perfil.descripciones)
    nombres = sorted(inspector.get_table_names(schema=esquema))
    if not nombres:
        return ()

    def por_tabla(leido: dict) -> dict:
        return {clave[1]: valor for clave, valor in leido.items()}

    columnas = _columnas(base, inspector, nombres)
    llaves = por_tabla(inspector.get_multi_pk_constraint(schema=esquema, filter_names=nombres))
    foraneas = por_tabla(inspector.get_multi_foreign_keys(schema=esquema, filter_names=nombres))
    checks = por_tabla(_opcional(
        lambda: inspector.get_multi_check_constraints(schema=esquema, filter_names=nombres), {}))
    comentarios = por_tabla(_opcional(
        lambda: inspector.get_multi_table_comment(schema=esquema, filter_names=nombres), {}))
    tablas = []
    for nombre in nombres:
        propia = descripciones.get(nombre, DescripcionTabla())
        tablas.append(Tabla(
            nombre=nombre,
            comentario=propia.descripcion or (comentarios.get(nombre) or {}).get("text"),
            columnas=tuple(
                Columna(c.nombre, c.tipo, propia.columnas.get(c.nombre) or c.comentario)
                for c in columnas.get(nombre, ())
            ),
            llave_primaria=tuple((llaves.get(nombre) or {}).get("constrained_columns") or ()),
            foraneas=tuple(
                LlaveForanea(
                    tuple(f["constrained_columns"]), f["referred_table"],
                    tuple(f["referred_columns"]),
                )
                for f in foraneas.get(nombre, ())
            ),
            # Los CHECK le dicen al modelo qué valores existen (por ejemplo, los estados)
            restricciones=tuple(
                r for c in checks.get(nombre, ()) if (r := _limpiar_check(c["sqltext"]))
            ),
        ))
    return tuple(tablas)


# Sin pg_collation, que SQLAlchemy consulta y algunas bases públicas no dejan leer
COLUMNAS_POSTGRESQL = text("""
    SELECT c.relname, a.attname, pg_catalog.format_type(a.atttypid, a.atttypmod),
           pg_catalog.col_description(c.oid, a.attnum)
    FROM pg_catalog.pg_class c
    JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
    JOIN pg_catalog.pg_attribute a ON a.attrelid = c.oid
    WHERE n.nspname = coalesce(:esquema, current_schema())
      AND c.relname = ANY(:tablas) AND a.attnum > 0 AND NOT a.attisdropped
    ORDER BY c.relname, a.attnum
""")


def _columnas(base: Base, inspector: Inspector, nombres: list[str]) -> dict[str, list[Columna]]:
    esquema = base.perfil.esquema
    try:
        leidas = inspector.get_multi_columns(schema=esquema, filter_names=nombres)
    except DBAPIError as error:
        if base.perfil.motor != "postgresql" or getattr(error.orig, "sqlstate", None) != SIN_PERMISO:
            raise
        logger.info("Columnas de %s leídas sin pg_collation: %s", base.perfil.nombre, error.orig)
        columnas: dict[str, list[Columna]] = {}
        with base.engine.connect() as conn:
            for tabla, columna, tipo, comentario in conn.execute(
                    COLUMNAS_POSTGRESQL, {"esquema": esquema, "tablas": nombres}):
                columnas.setdefault(tabla, []).append(Columna(columna, tipo.upper(), comentario))
        return columnas
    return {
        # MySQL agrega el COLLATE de cada columna: es ruido para el modelo
        clave[1]: [Columna(c["name"], str(c["type"]).split(" COLLATE ")[0], c.get("comment"))
                   for c in lista]
        for clave, lista in leidas.items()
    }


T = TypeVar("T")


def _opcional(leer: Callable[[], T], si_no: T) -> T:
    """SQLAlchemy no lee comentarios ni CHECK en todos los motores."""
    try:
        return leer()
    except NotImplementedError:
        return si_no


def _limpiar_check(condicion: str) -> str | None:
    if re.fullmatch(r'"?\w+"? IS NOT NULL', condicion):
        return None  # Oracle guarda cada NOT NULL como un CHECK
    return re.sub(r"_utf8mb4\\?'(.*?)\\?'", r"'\1'", condicion).replace("`", "")


def describir_esquema(tablas: tuple[Tabla, ...]) -> str:
    """Texto compacto del esquema para el prompt."""
    bloques = []
    for tabla in tablas:
        lineas = [f"TABLA {tabla.nombre}" + (f" -- {tabla.comentario}" if tabla.comentario else "")]
        for columna in tabla.columnas:
            comentario = f" -- {columna.comentario}" if columna.comentario else ""
            lineas.append(f"  {columna.nombre} {columna.tipo}{comentario}")
        lineas.append(f"  PRIMARY KEY ({', '.join(tabla.llave_primaria)})")
        for f in tabla.foraneas:
            lineas.append(f"  FOREIGN KEY ({', '.join(f.columnas)}) REFERENCES "
                          f"{f.tabla} ({', '.join(f.columnas_destino)})")
        lineas.extend(f"  CHECK ({r})" for r in tabla.restricciones)
        bloques.append("\n".join(lineas))
    return "\n\n".join(bloques)


def describir_indices(base: Base, tablas: list[str]) -> str:
    """Se lee siempre de nuevo: el modo administrador puede crear o borrar índices."""
    inspector, esquema = inspect(base.engine), base.perfil.esquema
    lineas = []
    for tabla in tablas:
        llave = inspector.get_pk_constraint(tabla, schema=esquema)["constrained_columns"]
        if llave:
            lineas.append(f"{tabla}: llave primaria ({', '.join(llave)})")
        lineas.extend(
            f"{tabla}: {i['name']} ({', '.join(c or 'expresión' for c in i['column_names'])})"
            + (" único" if i["unique"] else "")
            for i in inspector.get_indexes(tabla, schema=esquema))
    return "\n".join(lineas)
