"""Perfiles de conexión, guardados en la base propia de la app, y las bases que abren."""

import ssl
from dataclasses import dataclass, field, fields
from functools import lru_cache

from pydantic import SecretStr
from sqlalchemy import URL, Engine, create_engine, event, text
from sqlalchemy.exc import DBAPIError

from app.config import get_settings, leer_secreto
from app.db.motores import LOCALES, MOTORES, Motor
from app.security.cifrado import ErrorCifrado, descifrar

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
    # Una de las dos: variable de .env, o cifrada desde la pantalla Conexiones
    clave_env: str | None
    clave_cifrada: str | None = field(repr=False)
    modo: str
    descripciones: str | None
    max_segundos: int | None
    max_filas: int | None
    mcp: bool  # un asistente externo puede consultarla
    moneda: str | None  # código ISO; sin ella, los montos van sin símbolo
    # Su usuario puede escribir: no se usa en modo consulta ni por MCP
    solo_administrador: bool
    # Fuera de esta máquina, acepta conectar sin cifrar. Ver sin_cifrar() en conexiones.py
    sin_cifrar: bool


@dataclass(frozen=True)
class Base:
    """Una base conectada, con su usuario de solo lectura.

    La excepción son las de solo_administrador, que únicamente abren las rutas de /admin.
    """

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
              "FROM perfiles WHERE activa ORDER BY orden, nombre")


def listar_perfiles(app: Engine, administrar: bool = False) -> list[Perfil]:
    """Las bases activas. Las que pueden escribir, solo si se piden para administrar."""
    with app.connect() as conn:
        perfiles = [Perfil(**fila) for fila in conn.execute(LISTAR).mappings()]
    return [p for p in perfiles if administrar or not p.solo_administrador]


@lru_cache
def abrir(perfil: Perfil) -> Base:
    """Una conexión por perfil. Si el perfil cambia, se abre otra."""
    return Base(perfil, conectar(perfil, perfil.usuario, clave_de(perfil)))


def explicar_fallo(error: DBAPIError, base: str | None) -> str:
    """Qué base falló, sin el detalle del controlador: puede incluir host y usuario.

    base es la etiqueta de la base conectada; None, la base propia de la app.
    """
    if base is None:
        return "No hay conexión con agente_app, la base propia de la app."
    if getattr(error.orig, "sqlstate", None) == "42501":
        return f"El usuario de la base {base} no tiene permiso para esa lectura."
    return f"No hay conexión con la base {base}."


def clave_de(perfil: Perfil) -> SecretStr:
    if perfil.clave_cifrada:
        try:
            return descifrar(perfil.clave_cifrada)
        except ErrorCifrado as error:
            raise PerfilInvalido(str(error)) from error
    clave = leer_secreto(perfil.clave_env)
    if not clave:
        raise PerfilInvalido(f"Falta {perfil.clave_env} en el archivo .env.")
    return clave


def _tls_sin_verificar() -> ssl.SSLContext:
    """Cifra la conexión, aunque el certificado sea propio del servidor, que es lo habitual."""
    contexto = ssl.create_default_context()
    contexto.check_hostname = False
    contexto.verify_mode = ssl.CERT_NONE
    return contexto


def conectar(perfil: Perfil, usuario: str, clave: SecretStr) -> Engine:
    definicion = MOTORES[perfil.motor]
    consulta, base, opciones = {}, perfil.base, dict(definicion.opciones)
    remota = perfil.host.lower() not in LOCALES
    if perfil.motor == "oracle":
        consulta, base = {"service_name": perfil.base}, None
    elif perfil.motor == "sqlserver":
        consulta = {
            "driver": CONTROLADOR_ODBC,
            # Un certificado propio solo se acepta en esta máquina
            "TrustServerCertificate": "no" if remota and not perfil.sin_cifrar else "yes",
        }
    elif perfil.motor == "postgresql":
        if remota:
            # prefer: cifra si el servidor lo ofrece
            opciones["sslmode"] = "prefer" if perfil.sin_cifrar else "require"
        if perfil.esquema:
            # La tabla de perfiles exige que esquema sea un identificador simple
            opciones["options"] = f'-c search_path="{perfil.esquema}"'
    elif remota and not perfil.sin_cifrar:
        opciones["ssl"] = _tls_sin_verificar()
    url = URL.create(definicion.controlador, username=usuario, password=clave.get_secret_value(),
                     host=perfil.host, port=perfil.puerto, database=base, query=consulta)
    engine = create_engine(url, pool_pre_ping=True, connect_args=opciones)
    if perfil.motor == "oracle" and perfil.esquema:
        # Las tablas son de otro usuario: así se nombran sin prefijo. La tabla de
        # perfiles ya exige que esquema sea un identificador simple.
        @event.listens_for(engine, "connect")
        def _usar_esquema(conexion, _) -> None:
            with conexion.cursor() as cursor:
                cursor.execute(f"ALTER SESSION SET CURRENT_SCHEMA = {perfil.esquema}")
    return engine
