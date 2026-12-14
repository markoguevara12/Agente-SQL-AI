import logging

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy.exc import DBAPIError

from app.agent.examples import preguntas_de_ejemplo
from app.api.rules import RulesEngine
from app.api.status import BaseDep
from app.db.descripciones import DescripcionesInvalidas
from app.db.schema import describir_esquema, leer_esquema

logger = logging.getLogger(__name__)
router = APIRouter()


class Examples(BaseModel):
    questions: list[str]


@router.get("/examples")
def examples(base: BaseDep, app: RulesEngine) -> Examples:
    """Son una ayuda: si algo falla, la lista va vacía y la pantalla usa un texto genérico."""
    try:
        tablas = leer_esquema(base)
        if not tablas:
            return Examples(questions=[])
        return Examples(questions=preguntas_de_ejemplo(
            app, base.perfil.nombre, describir_esquema(tablas)))
    except (DBAPIError, DescripcionesInvalidas) as error:
        logger.warning("Sin preguntas de ejemplo para %s: %s", base.perfil.nombre, error)
        return Examples(questions=[])
