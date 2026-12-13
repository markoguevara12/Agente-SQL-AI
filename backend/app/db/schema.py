"""Lectura del esquema desde el catálogo. Solo estructura, nunca datos."""

from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy import Engine, inspect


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
def leer_esquema(engine: Engine) -> tuple[Tabla, ...]:
    """Se lee una vez por conexión. El modo administrador borra esta caché al ejecutar."""
    inspector = inspect(engine)
    return tuple(
        Tabla(
            nombre=nombre,
            comentario=inspector.get_table_comment(nombre)["text"],
            columnas=tuple(
                Columna(c["name"], str(c["type"]), c.get("comment"))
                for c in inspector.get_columns(nombre)
            ),
            llave_primaria=tuple(inspector.get_pk_constraint(nombre)["constrained_columns"]),
            foraneas=tuple(
                LlaveForanea(
                    tuple(f["constrained_columns"]), f["referred_table"],
                    tuple(f["referred_columns"]),
                )
                for f in inspector.get_foreign_keys(nombre)
            ),
            # Los CHECK le dicen al modelo qué valores existen (por ejemplo, los estados)
            restricciones=tuple(c["sqltext"] for c in inspector.get_check_constraints(nombre)),
        )
        for nombre in sorted(inspector.get_table_names())
    )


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


def describir_indices(engine: Engine, tablas: list[str]) -> str:
    """Se lee siempre de nuevo: el modo administrador puede crear o borrar índices."""
    inspector = inspect(engine)
    lineas = []
    for tabla in tablas:
        llave = inspector.get_pk_constraint(tabla)["constrained_columns"]
        if llave:
            lineas.append(f"{tabla}: llave primaria ({', '.join(llave)})")
        lineas.extend(
            f"{tabla}: {i['name']} ({', '.join(c or 'expresión' for c in i['column_names'])})"
            + (" único" if i["unique"] else "")
            for i in inspector.get_indexes(tabla))
    return "\n".join(lineas)
