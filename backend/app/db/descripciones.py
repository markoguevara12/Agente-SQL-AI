"""Descripciones de tablas y columnas escritas a mano, un archivo YAML por base.

Formato:

    ventas:
      descripcion: Encabezado de cada venta
      columnas:
        estado: "completada, pendiente o anulada"
"""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

CARPETA = Path(__file__).resolve().parents[2] / "descriptions"


class DescripcionesInvalidas(Exception):
    """El mensaje se le muestra al usuario."""


class DescripcionTabla(BaseModel):
    model_config = ConfigDict(extra="forbid")

    descripcion: str | None = None
    columnas: dict[str, str] = {}


FORMATO = TypeAdapter(dict[str, DescripcionTabla])


def cargar_descripciones(archivo: str | None) -> dict[str, DescripcionTabla]:
    if not archivo:
        return {}
    try:
        contenido = yaml.safe_load((CARPETA / archivo).read_text(encoding="utf-8"))
        return FORMATO.validate_python(contenido or {})
    except (OSError, yaml.YAMLError, ValidationError) as error:
        raise DescripcionesInvalidas(
            f"No se pudo leer descriptions/{archivo}. Revisá que exista y su formato.") from error
