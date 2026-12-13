import os
from functools import lru_cache
from pathlib import Path

from dotenv import dotenv_values
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

RAIZ = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Configuración leída de .env. La API no usa las credenciales del dueño de la base."""

    model_config = SettingsConfigDict(
        env_file=RAIZ / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5432
    postgres_db: str
    postgres_readonly_user: str
    postgres_readonly_password: SecretStr
    postgres_audit_user: str
    postgres_audit_password: SecretStr

    llm_provider: str
    llm_model: str

    query_timeout_seconds: int = Field(default=15, ge=1, le=300)
    query_max_rows: int = Field(default=500, ge=1, le=10_000)

    def llm_api_key(self) -> str | None:
        """Busca <PROVEEDOR>_API_KEY. Ollama no usa clave."""
        nombre = f"{self.llm_provider.upper()}_API_KEY"
        return os.environ.get(nombre) or dotenv_values(RAIZ / ".env").get(nombre) or None


@lru_cache
def get_settings() -> Settings:
    return Settings()
