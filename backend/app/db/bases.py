"""Perfiles de conexión, guardados en la base propia de la app, y las bases que abren."""

from dataclasses import dataclass, fields
from functools import lru_cache

from pydantic import SecretStr
from sqlalchemy import URL, Engine, create_engine, event, text

from app.config import get_settings, leer_secreto
from app.db.motores import LOCALES, MOTORES, Motor

CONTROLADOR_ODBC = "ODBC Driver 18 for SQL Server"


class PerfilInvalido(Exception):
    """El mensaje se le muestra al usuario."""


@dataclass(frozen=True)
class Perfil:
    nombre: str
    etiqueta: str
    motor: str
    host: str
    puerto: int
    base: str
    esquema: str | None
    usuario: str
    clave_env: str
    modo: str
    descripciones: str | None
    max_segundos: int | None
    max_filas: int | None
    mcp: bool  # un asistente externo puede consultarla
    moneda: str | None  # código ISO; sin ella, los montos van sin símbolo


@dataclass(frozen=True)
class Base:
    """Una base conectada, siempre con su usuario de solo lectura."""

    perfil: Perfil
    engine: Engine

    @property
    def motor(self) -> Motor:
        return MOTORES[self.perfil.motor]

    @property
    def max_segundos(self) -> int:
        return self.perfil.max_segundos or get_settings().query_timeout_seconds

    @property
    def max_filas(self) -> int:
        return self.perfil.max_filas or get_settings().query_max_rows

    @property
    def esquemas(self) -> frozenset[str]:
        """Nombres con los que el SQL puede calificar una tabla, en minúsculas."""
        propio = self.perfil.esquema or self.motor.esquema_predeterminado
        if self.perfil.motor == "mysql":
            propio = self.perfil.base  # en MySQL el esquema es la base
        return frozenset({"", (propio or "").lower()})


LISTAR = text(f"SELECT {', '.join(f.name for f in fields(Perfil))} "
              "FROM perfiles ORDER BY orden, nombre")


def listar_perfiles(app: Engine) -> list[Perfil]:
    with app.connect() as conn:
        return [Perfil(**fila) for fila in conn.execute(LISTAR).mappings()]


@lru_cache
def abrir(perfil: Perfil) -> Base:
    """Una conexión por perfil. Si el perfil cambia, se abre otra."""
    clave = leer_secreto(perfil.clave_env)
    if not clave:
        raise PerfilInvalido(f"Falta {perfil.clave_env} en el archivo .env.")
    return Base(perfil, conectar(perfil, perfil.usuario, clave))


def conectar(perfil: Perfil, usuario: str, clave: SecretStr) -> Engine:
    definicion = MOTORES[perfil.motor]
    consulta, base = {}, perfil.base
    if perfil.motor == "oracle":
        consulta, base = {"service_name": perfil.base}, None
    elif perfil.motor == "sqlserver":
        consulta = {
            "driver": CONTROLADOR_ODBC,
            # Un certificado propio solo se acepta en esta máquina
            "TrustServerCertificate": "yes" if perfil.host in LOCALES else "no",
        }
    url = URL.create(definicion.controlador, username=usuario, password=clave.get_secret_value(),
                     host=perfil.host, port=perfil.puerto, database=base, query=consulta)
    engine = create_engine(url, pool_pre_ping=True, connect_args=definicion.opciones)
    if perfil.motor == "oracle" and perfil.esquema:
        # Las tablas son de otro usuario: así se nombran sin prefijo. La tabla de
        # perfiles ya exige que esquema sea un identificador simple.
        @event.listens_for(engine, "connect")
        def _usar_esquema(conexion, _) -> None:
            with conexion.cursor() as cursor:
                cursor.execute(f"ALTER SESSION SET CURRENT_SCHEMA = {perfil.esquema}")
    return engine
