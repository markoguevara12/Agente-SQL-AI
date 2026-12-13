from functools import lru_cache

from sqlalchemy import URL, Engine, create_engine

from app.config import get_settings
from app.db.bases import Perfil, conectar


@lru_cache
def get_app_engine() -> Engine:
    """Base propia de la app. Su usuario solo inserta en la auditoría y lee los perfiles."""
    settings = get_settings()
    url = URL.create(
        "postgresql+psycopg",
        username=settings.postgres_audit_user,
        password=settings.postgres_audit_password.get_secret_value(),
        host=settings.postgres_host,
        port=settings.postgres_port,
        database=settings.app_db,
    )
    return create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 3})


@lru_cache
def get_admin_engine(perfil: Perfil) -> Engine:
    """Conexión del modo administrador: dueña de las tablas, sin ser superusuario."""
    settings = get_settings()
    return conectar(perfil, settings.postgres_admin_user, settings.postgres_admin_password)
