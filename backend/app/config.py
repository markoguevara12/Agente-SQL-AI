import os
from functools import lru_cache
from pathlib import Path

from dotenv import dotenv_values
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

RAIZ = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Configuración leída de .env. La API no usa las credenciales del dueño de la base."""

    model_config = SettingsConfigDict(
        env_file=RAIZ / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5432
    # Base propia: auditoría y perfiles. Las bases conectadas salen de esos perfiles.
    app_db: str = "agente_app"
    postgres_audit_user: str
    postgres_audit_password: SecretStr
    postgres_rules_user: str
    postgres_rules_password: SecretStr
    # Pantalla Conexiones: su usuario, y la llave que cifra las contraseñas guardadas
    postgres_connections_user: str | None = None
    postgres_connections_password: SecretStr | None = None
    connections_key: SecretStr | None = None

    llm_provider: str
    llm_model: str

    query_timeout_seconds: int = Field(default=15, ge=1, le=300)
    # Con más tablas que esto, al modelo le llegan completas solo las de la pregunta
    schema_max_tables: int = Field(default=30, ge=5, le=500)
    query_max_rows: int = Field(default=500, ge=1, le=10_000)

    # Demo pública. En Render arranca así aunque se olvide definirla: ahí cualquiera puede entrar
    demo_mode: bool = Field(default_factory=lambda: "RENDER" in os.environ)

    # Modo administrador. Apagado salvo que se active en .env.
    admin_enabled: bool = False
    admin_key: SecretStr | None = None
    postgres_admin_user: str | None = None
    postgres_admin_password: SecretStr | None = None
    admin_timeout_seconds: int = Field(default=60, ge=1, le=3600)

    @model_validator(mode="after")
    def _administrador_completo(self):
        if self.admin_enabled and self.demo_mode:
            raise ValueError("La demo todavía no admite el modo administrador: los cambios que se "
                             "aprueben serían reales. Poné ADMIN_ENABLED=false")
        if self.admin_enabled:
            if not self.admin_key or len(self.admin_key.get_secret_value()) < 16:
                raise ValueError("ADMIN_ENABLED=true exige una ADMIN_KEY de 16 caracteres o más")
            if not self.postgres_admin_user or not self.postgres_admin_password:
                raise ValueError("ADMIN_ENABLED=true exige POSTGRES_ADMIN_USER y su contraseña")
        return self

    def llm_api_key(self) -> str | None:
        """Busca <PROVEEDOR>_API_KEY. Ollama no usa clave."""
        clave = leer_secreto(f"{self.llm_provider.upper()}_API_KEY")
        return clave.get_secret_value() if clave else None


def leer_secreto(variable: str) -> SecretStr | None:
    """Variables cuyo nombre se conoce recién al usarlas: según el proveedor o el perfil."""
    valor = os.environ.get(variable) or dotenv_values(RAIZ / ".env").get(variable)
    return SecretStr(valor) if valor else None


@lru_cache
def get_settings() -> Settings:
    return Settings()
