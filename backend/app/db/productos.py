"""Cuántos productos de la base conectada entran en cada grupo. Solo cuenta, nunca lee filas."""

import logging

from sqlalchemy import case, column, func, or_, select, table

from app.db.bases import Base
from app.db.reglas import Grupo
from app.db.schema import leer_esquema

logger = logging.getLogger(__name__)

TABLAS = ("productos", "producto", "products", "product")
COLUMNAS = ("codigo", "code", "sku")


def _codigo_de_productos(base: Base) -> tuple[str, str] | None:
    """La tabla de productos y su columna de código, si el esquema las tiene."""
    for tabla in leer_esquema(base):
        if tabla.nombre.lower() in TABLAS:
            columnas = {c.nombre.lower(): c.nombre for c in tabla.columnas}
            for nombre in COLUMNAS:
                if nombre in columnas:
                    return tabla.nombre, columnas[nombre]
    return None


def contar(base: Base, grupos: tuple[Grupo, ...]) -> dict[int, int]:
    """Por id de grupo. Vacío si la base no tiene productos con código o no responde."""
    if not grupos:
        return {}
    try:
        destino = _codigo_de_productos(base)
        if destino is None:
            return {}
        codigo = func.upper(column(destino[1]))
        productos = table(destino[0], column(destino[1]), schema=base.perfil.esquema)
        # Los patrones ya vienen en mayúsculas; autoescape: «_» y «%» son parte del código
        condiciones = [
            or_(*(codigo.startswith(p[:-1], autoescape=True) if p.endswith("*") else codigo == p
                  for p in g.patrones))
            for g in grupos
        ]
        consulta = select(*(func.count(case((c, 1))) for c in condiciones)).select_from(productos)
        with base.engine.connect() as conn:
            fila = conn.execute(consulta).one()
    except Exception as error:  # el número es un extra: sin él, la página sigue
        logger.warning("No se pudieron contar los productos de %s: %s", base.perfil.nombre, error)
        return {}
    return {g.id: n for g, n in zip(grupos, fila, strict=True)}
