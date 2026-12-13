import pytest
from sqlalchemy.exc import DBAPIError, ProgrammingError

from app.db.bases import abrir, listar_perfiles
from app.db.engine import get_app_engine


def abrir_perfil(nombre):
    """Abre la base de un perfil real, o salta la prueba si ese motor está apagado."""
    try:
        perfil = next(p for p in listar_perfiles(get_app_engine()) if p.nombre == nombre)
        base = abrir(perfil)
        base.engine.connect().close()
    except ProgrammingError:
        raise  # la base responde: falta aplicar un script de database/schema
    except DBAPIError:
        pytest.skip(f"{nombre} no responde: levantalo con Docker Compose")
    return base


@pytest.fixture(scope="session")
def postgres():
    """Base real de Docker, con su perfil."""
    return abrir_perfil("postgresql")


@pytest.fixture(scope="session")
def engine(postgres):
    return postgres.engine
