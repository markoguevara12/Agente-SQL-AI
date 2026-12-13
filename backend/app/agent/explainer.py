"""Explica una tabla y propone preguntas. Al modelo solo le llega el esquema."""

import re
from threading import Lock
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints, ValidationError

from app.agent.llm import ErrorIA, completar

INSTRUCCIONES = """\
Explicás bases de datos a personas de negocio que nunca vieron esta base.

Respondé solo con un objeto JSON, sin texto adicional:
{{"description": "...", "questions": ["...", "...", "..."]}}

- description: para qué sirve la tabla indicada y cómo se relaciona con las demás, en dos o
  tres oraciones en español sencillo.
- questions: tres preguntas de negocio en español que se respondan con una consulta SELECT
  sobre esa tabla y las relacionadas. Sin nombres técnicos de tablas ni columnas.
- Basate solo en el esquema. No inventes valores, nombres ni cifras.

Esquema:
{esquema}
"""


class Explicacion(BaseModel):
    # Los límites de las preguntas son los mismos que acepta /ask
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1,
                                                  max_length=1500)]
    questions: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=3,
                                                     max_length=500)]] = Field(min_length=1)


# La clave incluye el esquema: si cambia, la explicación vieja deja de usarse.
# Dura lo que dure el proceso; alcanza para no gastar la capa gratuita en repetir.
_guardadas: dict[tuple[str, str], Explicacion] = {}
_candado = Lock()


def explicar_tabla(tabla: str, esquema: str) -> Explicacion:
    clave = (tabla, esquema)
    with _candado:  # dos clics a la vez sobre la misma tabla hacen una sola llamada
        if clave not in _guardadas:
            _guardadas[clave] = _interpretar(completar([
                {"role": "system", "content": INSTRUCCIONES.format(esquema=esquema)},
                {"role": "user", "content": f"Explicá la tabla {tabla}."},
            ]))
        return _guardadas[clave]


def _interpretar(respuesta: str) -> Explicacion:
    objeto = re.search(r"\{.*\}", respuesta, re.DOTALL)
    try:
        explicacion = Explicacion.model_validate_json(objeto.group(0) if objeto else "")
    except ValidationError as error:
        raise ErrorIA("La IA no devolvió una explicación válida. Probá de nuevo.") from error
    return explicacion.model_copy(update={"questions": explicacion.questions[:3]})
