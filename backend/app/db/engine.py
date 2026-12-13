from functools import lru_cache

from pydantic import SecretStr
from sqlalchemy import URL, Engine, create_engine

from app.config import get_settings


def _crear_engine(usuario: str, clave: SecretStr) -> Engine:
    settings = get_settings()
    url = URL.create(
        "postgresql+psycopg",
        username=usuario,
        password=clave.get_secret_value(),
        host=settings.postgres_host,
        port=settings.postgres_port,
        database=settings.postgres_db,
    )
    return create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 3})


@lru_cache
def get_readonly_engine() -> Engine:
    """Conexión del modo consulta: siempre con el usuario de solo lectura."""
    settings = get_settings()
    return _crear_engine(settings.postgres_readonly_user, settings.postgres_readonly_password)


@lru_cache
def get_audit_engine() -> Engine:
    """Conexión de la auditoría: su usuario solo puede insertar registros."""
    settings = get_settings()
    return _crear_engine(settings.postgres_audit_user, settings.postgres_audit_password)


@lru_cache
def get_admin_engine() -> Engine:
    """Conexión del modo administrador: dueña de las tablas, sin ser superusuario."""
    settings = get_settings()
    return _crear_engine(settings.postgres_admin_user, settings.postgres_admin_password)
