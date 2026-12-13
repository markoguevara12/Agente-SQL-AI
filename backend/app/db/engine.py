from functools import lru_cache

from sqlalchemy import URL, Engine, create_engine

from app.config import get_settings


@lru_cache
def get_readonly_engine() -> Engine:
    """Conexión del modo consulta: siempre con el usuario de solo lectura."""
    settings = get_settings()
    url = URL.create(
        "postgresql+psycopg",
        username=settings.postgres_readonly_user,
        password=settings.postgres_readonly_password.get_secret_value(),
        host=settings.postgres_host,
        port=settings.postgres_port,
        database=settings.postgres_db,
    )
    return create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 3})
