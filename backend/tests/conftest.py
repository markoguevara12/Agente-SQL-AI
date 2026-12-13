import pytest
from sqlalchemy.exc import OperationalError

from app.db.engine import get_readonly_engine


@pytest.fixture(scope="session")
def engine():
    """Base real de Docker. Sin ella, las pruebas de integración se saltan."""
    engine = get_readonly_engine()
    try:
        engine.connect().close()
    except OperationalError:
        pytest.skip("PostgreSQL no responde: corré `docker compose up -d`")
    return engine
