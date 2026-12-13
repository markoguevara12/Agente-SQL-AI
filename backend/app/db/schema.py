"""Lectura del esquema desde el catálogo. Solo estructura, nunca datos."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import TypeVar

from sqlalchemy import inspect

from app.db.bases import Base
from app.db.descripciones import DescripcionTabla, cargar_descripciones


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
    """Se lee una vez por conexión. El modo administrador borra esta caché al ejecutar."""
    inspector, esquema = inspect(base.engine), base.perfil.esquema
    descripciones = cargar_descripciones(base.perfil.descripciones)
    tablas = []
    for nombre in sorted(inspector.get_table_names(schema=esquema)):
        propia = descripciones.get(nombre, DescripcionTabla())
        tablas.append(Tabla(
            nombre=nombre,
            comentario=propia.descripcion or _opcional(
                lambda: inspector.get_table_comment(nombre, schema=esquema)["text"], None),
            columnas=tuple(
                # MySQL agrega el COLLATE de cada columna: es ruido para el modelo
                Columna(c["name"], str(c["type"]).split(" COLLATE ")[0],
                        propia.columnas.get(c["name"]) or c.get("comment"))
                for c in inspector.get_columns(nombre, schema=esquema)
            ),
            llave_primaria=tuple(
                inspector.get_pk_constraint(nombre, schema=esquema)["constrained_columns"]),
            foraneas=tuple(
                LlaveForanea(
                    tuple(f["constrained_columns"]), f["referred_table"],
                    tuple(f["referred_columns"]),
                )
                for f in inspector.get_foreign_keys(nombre, schema=esquema)
            ),
            # Los CHECK le dicen al modelo qué valores existen (por ejemplo, los estados)
            restricciones=tuple(
                r for c in _opcional(
                    lambda: inspector.get_check_constraints(nombre, schema=esquema), [])
                if (r := _limpiar_check(c["sqltext"]))
            ),
        ))
    return tuple(tablas)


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
