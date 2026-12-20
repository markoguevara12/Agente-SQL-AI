"""Alta y cambio de perfiles desde la pantalla Conexiones, con su prueba de conexión."""

import logging
import re
import unicodedata
from dataclasses import dataclass, fields, replace
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, SecretStr, model_validator
from sqlalchemy import URL, Connection, Engine, create_engine, inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.config import get_settings
from app.db.bases import Perfil, PerfilInvalido, abrir, clave_de, conectar
from app.db.motores import LOCALES, MOTORES, Fallo
from app.db.permisos import manda_en_el_servidor, permisos_de_escritura, sql_para_lector
from app.db.schema import leer_esquema
from app.security.cifrado import cifrar

logger = logging.getLogger(__name__)

SEGUNDOS_PARA_PROBAR = 15
NO_EXISTE = "Esa conexión no existe."
# Sin comas, barras ni punto y coma: no se pueden colar otros servidores ni más opciones
HOST = re.compile(r"[A-Za-z0-9]([A-Za-z0-9_.-]{0,253}[A-Za-z0-9])?|[0-9A-Fa-f:]*:[0-9A-Fa-f:]+")
BASE = re.compile(r"[\w$#.-]+( [\w$#.-]+)*")
DESTINO = ("motor", "host", "puerto", "base", "esquema", "usuario", "sin_cifrar")
ESQUEMA = re.compile(r"[A-Za-z][A-Za-z0-9_$#]*")


class ErrorConexion(Exception):
    """El mensaje se le muestra al usuario."""


class NoExiste(ErrorConexion):
    pass


# --- Lo que escribe el usuario -----------------------------------------------------------


def _con(patron: re.Pattern, mensaje: str) -> AfterValidator:
    def validar(valor: str) -> str:
        valor = valor.strip()
        if not patron.fullmatch(valor):
            raise ValueError(mensaje)
        return valor

    return AfterValidator(validar)


def _etiqueta(valor: str) -> str:
    valor = " ".join(valor.split())
    if not valor.isprintable() or not _identificador(valor):
        raise ValueError("Poné un nombre con letras o números.")
    return valor


def _usuario(valor: str) -> str:
    valor = valor.strip()
    if not valor or not valor.isprintable():
        raise ValueError("Falta el usuario, o tiene caracteres que no se admiten.")
    return valor


def _clave(valor: SecretStr) -> SecretStr:
    if any(ord(c) < 32 for c in valor.get_secret_value()):
        raise ValueError("La contraseña tiene caracteres que no se admiten.")
    return valor


class ConexionNueva(BaseModel):
    """La API usa los alias en inglés."""

    model_config = ConfigDict(populate_by_name=True)

    etiqueta: Annotated[str, AfterValidator(_etiqueta)] = Field(alias="label", max_length=80)
    motor: Literal["postgresql", "oracle", "mysql", "sqlserver"] = Field(alias="engine")
    host: Annotated[str, _con(HOST, "El servidor lleva solo el nombre o la dirección IP, sin "
                                    "puerto ni «http».")] = Field(max_length=255)
    puerto: int = Field(alias="port", ge=1, le=65535)
    base: Annotated[str, _con(BASE, "El nombre de la base lleva letras, números, guiones o "
                                    "puntos.")] = Field(alias="database", max_length=128)
    esquema: Annotated[str, Field(max_length=128), _con(
        ESQUEMA, "El esquema lleva letras, números y guiones bajos, y empieza con una letra.",
    )] | None = Field(default=None, alias="schema")
    usuario: Annotated[str, AfterValidator(_usuario)] = Field(alias="user", max_length=128)
    # Vacía al editar: se conserva la guardada
    clave: Annotated[SecretStr, Field(max_length=200), AfterValidator(_clave)] | None = Field(
        default=None, alias="password")
    moneda: str | None = Field(default=None, alias="currency", pattern=r"^[A-Z]{3}$")
    # Acepta un usuario que puede escribir. Si resulta de solo lectura, se guarda como tal
    solo_administrador: bool = Field(default=False, alias="admin_only")
    # Fuera de esta máquina, acepta conectar sin cifrar
    sin_cifrar: bool = Field(default=False, alias="unencrypted")

    @model_validator(mode="after")
    def _coherente(self):
        if self.clave and not self.clave.get_secret_value():
            self.clave = None
        if self.motor in ("mysql", "sqlserver"):
            # En MySQL el esquema es la base; en SQL Server, el predeterminado del usuario
            self.esquema = None
        return self

    def datos(self) -> dict:
        """Todo menos la contraseña."""
        return self.model_dump(exclude={"clave"})


def _identificador(etiqueta: str) -> str:
    """«Ventas México» → ventas-mexico, el nombre interno del perfil."""
    sin_tildes = unicodedata.normalize("NFKD", etiqueta).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sin_tildes.lower()).strip("-")[:36]


# --- Perfiles guardados ------------------------------------------------------------------


@dataclass(frozen=True)
class Conexion:
    perfil: Perfil
    activa: bool


@lru_cache
def get_connections_engine() -> Engine:
    """Su usuario solo puede leer, crear y cambiar perfiles."""
    settings = get_settings()
    if not settings.postgres_connections_user or not settings.postgres_connections_password:
        raise PerfilInvalido("Faltan POSTGRES_CONNECTIONS_USER y su contraseña en el archivo .env.")
    url = URL.create(
        "postgresql+psycopg",
        username=settings.postgres_connections_user,
        password=settings.postgres_connections_password.get_secret_value(),
        host=settings.postgres_host,
        port=settings.postgres_port,
        database=settings.app_db,
    )
    # hide_parameters: un error no debe mostrar lo que se estaba guardando
    return create_engine(url, pool_pre_ping=True, hide_parameters=True,
                         connect_args={"connect_timeout": 3})


LISTAR = text(f"SELECT {', '.join(f.name for f in fields(Perfil))}, activa FROM perfiles "
              "ORDER BY activa DESC, orden, nombre")


def listar(conn: Connection) -> list[Conexion]:
    """Todas, también las desactivadas."""
    filas = [dict(fila) for fila in conn.execute(LISTAR).mappings()]
    return [Conexion(activa=fila.pop("activa"), perfil=Perfil(**fila)) for fila in filas]


def buscar(conn: Connection, nombre: str) -> Conexion:
    encontrada = next((c for c in listar(conn) if c.perfil.nombre == nombre), None)
    if encontrada is None:
        raise NoExiste(NO_EXISTE)
    return encontrada


def preparar(nueva: ConexionNueva, actual: Perfil | None) -> tuple[Perfil, SecretStr]:
    """El perfil como quedaría, y su contraseña. No guarda nada."""
    datos = nueva.datos()
    if actual is None:
        if nueva.clave is None:
            raise ErrorConexion("Falta la contraseña.")
        return Perfil(nombre="", clave_env=None, clave_cifrada=None, modo="consulta",
                      descripciones=None, max_segundos=None, max_filas=None, mcp=False,
                      **datos), nueva.clave

    cambiadas = {columna for columna, valor in datos.items() if valor != getattr(actual, columna)}
    if actual.modo == "administrador" and cambiadas & {"motor", "host", "puerto", "base"}:
        # El modo administrador usa la contraseña de .env: cambiar el destino la enviaría ahí
        raise ErrorConexion("Esta base permite el modo administrador: su motor, servidor, puerto "
                            "y base no se cambian desde acá.")
    # Si no, alcanzaría con cambiar el servidor para que la guardada llegue a otro lado
    if nueva.clave is None and cambiadas & {"motor", "host", "puerto", "usuario"}:
        raise ErrorConexion("Cambiaste el motor, el servidor, el puerto o el usuario: volvé a "
                            "escribir la contraseña.")
    return replace(actual, **datos), nueva.clave or clave_de(actual)


# --- Prueba de conexión ------------------------------------------------------------------


@dataclass(frozen=True)
class Prueba:
    ok: bool  # sirve para el modo consulta
    mensaje: str
    administrador: bool = False  # puede escribir, y sirve solo para el modo administrador
    # Permisos que sobran, y cómo crear un usuario sin ellos
    sobran: tuple[str, ...] = ()
    solucion: str | None = None
    aviso: str | None = None


# Por qué estos motores todavía no tienen modo administrador
SIN_ADMINISTRADOR = {
    "oracle": "Por ahora solo PostgreSQL tiene modo administrador, porque ahí todo cambio que "
              "falla se deshace. En Oracle, un CREATE, ALTER o DROP se confirma solo y no tiene "
              "vuelta atrás.",
    "mysql": "Por ahora solo PostgreSQL tiene modo administrador, porque ahí todo cambio que "
             "falla se deshace. En MySQL, un CREATE, ALTER o DROP se confirma solo y no tiene "
             "vuelta atrás.",
    "sqlserver": "Por ahora solo PostgreSQL tiene modo administrador: calcular el impacto de un "
                 "cambio antes de aprobarlo todavía no está hecho para SQL Server.",
}


def probar(perfil: Perfil, clave: SecretStr) -> Prueba:
    """Se conecta, revisa que el usuario solo pueda leer y cuenta las tablas que ve."""
    motor = MOTORES[perfil.motor]
    engine = conectar(perfil, perfil.usuario, clave)
    try:
        with engine.connect() as conn:
            motor.limitar(conn, SEGUNDOS_PARA_PROBAR)
            sobran = permisos_de_escritura(conn, perfil.motor)
            superusuario = bool(sobran) and perfil.motor == "postgresql" and (
                manda_en_el_servidor(conn))
            tablas = len(inspect(conn).get_table_names(schema=perfil.esquema))
    except DBAPIError as error:
        fallo = motor.leer_fallo(error.orig)
        # Solo el código: el mensaje puede incluir el servidor y el usuario
        logger.warning("Falló la prueba de conexión (%s %s)", perfil.motor, fallo.codigo)
        return Prueba(False, explicar_fallo(perfil, fallo, str(error.orig)))
    finally:
        engine.dispose()

    solucion = sql_para_lector(perfil.motor, perfil.base, perfil.esquema)
    if perfil.motor in SIN_ADMINISTRADOR and sobran:
        return Prueba(False, "Este usuario puede modificar la base, y no se puede guardar. "
                      + SIN_ADMINISTRADOR[perfil.motor], sobran=tuple(sobran), solucion=solucion)
    if superusuario:
        return Prueba(False, "No se admiten superusuarios, tampoco en el modo administrador: "
                             "alcanzan todo el servidor, no solo esta base. Usá el dueño de las "
                             "tablas, o uno de solo lectura.",
                      sobran=tuple(sobran), solucion=solucion)
    if tablas == 0:
        pista = {"oracle": " Si las tablas son de otro usuario, escribilo en Esquema.",
                 "postgresql": " Revisá también el esquema."}.get(perfil.motor, "")
        return Prueba(False, "La conexión funciona, pero este usuario no ve ninguna tabla: dale "
                             f"permiso de lectura.{pista}", solucion=solucion)
    cantidad = f"{tablas} {'tabla' if tablas == 1 else 'tablas'}"
    if sobran:
        return Prueba(False, f"Conectada, puede modificar la base, {cantidad}.", administrador=True,
                      sobran=tuple(sobran), solucion=solucion)
    aviso = riesgo_de_red(perfil)
    return Prueba(True, f"Conectada, solo lectura, {cantidad}.", aviso=aviso)


def riesgo_de_red(perfil: Perfil) -> str | None:
    """Qué puede ver alguien en la red, o None si la conexión va cifrada o no sale de esta PC."""
    if perfil.host.lower() in LOCALES:
        return None
    if perfil.motor == "oracle":
        return ("Sin cifrar: la contraseña y los resultados viajan legibles por la red. Oracle "
                "va así siempre desde esta app.")
    if not perfil.sin_cifrar:
        return None
    if perfil.motor == "sqlserver":
        return ("Sin verificar el certificado: alguien en la red podría hacerse pasar por el "
                "servidor y leer la contraseña y los resultados.")
    return ("Puede ir sin cifrar: la contraseña y los resultados viajarían legibles por la red, si "
            "el servidor no ofrece cifrado.")


FALLOS = [
    # Primero: SQL Server informa esto junto con un error de inicio de sesión
    (r"3D000|\b1049\b|\b4060\b|ORA-1251[48]|DPY-600[13]|database \"[^\"]*\" does not exist",
     "No existe una base con ese nombre en el servidor, o el usuario no puede entrar."),
    (r"28P01|\b1045\b|ORA-01017|18456|password authentication failed",
     "El usuario o la contraseña no son correctos."),
    (r"ORA-2800[01]", "El usuario está bloqueado o su contraseña venció."),
    (r"ORA-01045|\b1044\b|permission denied for database",
     "El usuario existe, pero no tiene permiso para entrar a esa base."),
    (r"IM002", "Falta instalar el ODBC Driver 18 de SQL Server en esta máquina."),
    (r"support SSL|SSL is required|certificate",
     "El servidor no ofrece una conexión cifrada y confiable, obligatoria fuera de esta máquina. "
     "Si es una red de confianza, marcá «Acepto conectar sin cifrar»."),
]


def explicar_fallo(perfil: Perfil, fallo: Fallo, detalle: str) -> str:
    """Los motores avisan cada uno a su manera, y con textos en inglés."""
    for patron, mensaje in FALLOS:
        if re.search(patron, f"{fallo.codigo} {detalle}", re.IGNORECASE):
            return mensaje
    if fallo.tipo == "tiempo":
        return "El servidor tardó demasiado en responder."
    if fallo.tipo == "conexion":
        return (f"No se pudo llegar al servidor. Revisá la dirección, el puerto {perfil.puerto} y "
                "que la base esté encendida.")
    return f"La base rechazó la prueba (código {fallo.codigo})."


# --- Cambios -----------------------------------------------------------------------------


def _exigir_prueba(perfil: Perfil, clave: SecretStr) -> bool:
    """Devuelve si queda solo para administrar. Lo deciden los permisos, no quien la guarda."""
    prueba = probar(perfil, clave)
    if prueba.ok:
        return False
    if prueba.administrador and perfil.modo == "administrador":
        raise ErrorConexion("Esta base ya permite el modo administrador con otro usuario: para las "
                            "consultas tiene que quedar uno de solo lectura.")
    if prueba.administrador and perfil.solo_administrador:
        return True
    sobran = f" Puede: {'; '.join(prueba.sobran)}." if prueba.sobran else ""
    if prueba.administrador:
        sobran += " Para guardarla solo para el modo administrador, volvé a probarla y confirmalo."
    raise ErrorConexion(prueba.mensaje + sobran)


def _exigir_otra_de_consulta(conexiones: list[Conexion], nombre: str) -> None:
    if not any(c.activa and not c.perfil.solo_administrador and c.perfil.nombre != nombre
               for c in conexiones):
        raise ErrorConexion("Es la única base para consultar: activá o agregá otra antes.")


def _exigir_etiqueta_libre(conexiones: list[Conexion], etiqueta: str, propia: str | None) -> None:
    if any(c.perfil.etiqueta.lower() == etiqueta.lower() and c.perfil.nombre != propia
           for c in conexiones):
        raise ErrorConexion(f"Ya hay una conexión que se llama {etiqueta}.")


def _olvidar() -> None:
    """Las conexiones abiertas y los esquemas leídos pueden ser de antes del cambio."""
    abrir.cache_clear()
    leer_esquema.cache_clear()


def crear(engine: Engine, nueva: ConexionNueva) -> Conexion:
    perfil, clave = preparar(nueva, None)
    cifrada = cifrar(clave)  # antes de probar: sin la llave no se va a poder guardar
    solo_administrador = _exigir_prueba(perfil, clave)
    raiz = _identificador(perfil.etiqueta)
    with engine.begin() as conn:
        conexiones = listar(conn)
        _exigir_etiqueta_libre(conexiones, perfil.etiqueta, None)
        usados = {c.perfil.nombre for c in conexiones}
        nombre = next(n for n in (raiz, *(f"{raiz}-{i}" for i in range(2, 1000)))
                      if n not in usados)
        try:
            conn.execute(text("""
                INSERT INTO perfiles (nombre, etiqueta, motor, host, puerto, base, esquema, usuario,
                                      clave_cifrada, moneda, solo_administrador, sin_cifrar)
                VALUES (:nombre, :etiqueta, :motor, :host, :puerto, :base, :esquema, :usuario,
                        :cifrada, :moneda, :solo_administrador, :sin_cifrar)"""),
                nueva.datos() | {"nombre": nombre, "cifrada": cifrada,
                                 "solo_administrador": solo_administrador})
        except IntegrityError as error:
            raise ErrorConexion("No se pudo guardar. Probá con otro nombre.") from error
        creada = buscar(conn, nombre)
    logger.info("Conexión creada: %s", nombre)
    return creada


def cambiar(engine: Engine, nombre: str, nueva: ConexionNueva) -> Conexion:
    with engine.connect() as conn:
        actual = buscar(conn, nombre).perfil
    perfil, clave = preparar(nueva, actual)
    clave_env, cifrada = actual.clave_env, actual.clave_cifrada
    if nueva.clave:
        clave_env, cifrada = None, cifrar(nueva.clave)
    solo_administrador = _exigir_prueba(perfil, clave)
    # MCP se autoriza para una base en particular: si ahora es otra, hay que volver a hacerlo
    mismo_destino = all(getattr(perfil, c) == getattr(actual, c) for c in DESTINO)
    with engine.begin() as conn:
        conexiones = _bloquear(conn)
        _exigir_etiqueta_libre(conexiones, perfil.etiqueta, nombre)
        if solo_administrador and not actual.solo_administrador:
            _exigir_otra_de_consulta(conexiones, nombre)
        conn.execute(text("""
            UPDATE perfiles SET etiqueta = :etiqueta, motor = :motor, host = :host,
                puerto = :puerto, base = :base, esquema = :esquema, usuario = :usuario,
                clave_env = :clave_env, clave_cifrada = :cifrada, moneda = :moneda,
                sin_cifrar = :sin_cifrar,
                solo_administrador = :solo_administrador, mcp = mcp AND :conserva_mcp
            WHERE nombre = :nombre"""),
            nueva.datos() | {"nombre": nombre, "clave_env": clave_env, "cifrada": cifrada,
                             "solo_administrador": solo_administrador,
                             "conserva_mcp": mismo_destino and not solo_administrador})
        cambiada = buscar(conn, nombre)
    _olvidar()
    logger.info("Conexión cambiada: %s", nombre)
    return cambiada


def _bloquear(conn: Connection) -> list[Conexion]:
    """Dos pedidos a la vez no pueden sacar las dos últimas bases de consulta."""
    conn.execute(text("SELECT 1 FROM perfiles ORDER BY nombre FOR UPDATE"))
    return listar(conn)


def activar(engine: Engine, nombre: str, activa: bool) -> Conexion:
    with engine.begin() as conn:
        conexiones = _bloquear(conn)
        if not activa and not buscar(conn, nombre).perfil.solo_administrador:
            _exigir_otra_de_consulta(conexiones, nombre)
        # Al desactivarla se apaga MCP: si se reactiva, hay que volver a autorizarlo
        conn.execute(text("UPDATE perfiles SET activa = :activa, mcp = mcp AND :activa "
                          "WHERE nombre = :nombre"), {"activa": activa, "nombre": nombre})
        resultado = buscar(conn, nombre)
    _olvidar()
    logger.info("Conexión %s: %s", "activada" if activa else "desactivada", nombre)
    return resultado


def habilitar_mcp(engine: Engine, nombre: str, habilitado: bool) -> Conexion:
    with engine.begin() as conn:
        conexion = buscar(conn, nombre)
        if habilitado and conexion.perfil.solo_administrador:
            raise ErrorConexion("Una base con permisos de escritura no se puede habilitar para MCP.")
        if habilitado and not conexion.activa:
            raise ErrorConexion("Activá la base antes de habilitarla para MCP.")
        conn.execute(text("UPDATE perfiles SET mcp = :mcp WHERE nombre = :nombre"),
                     {"mcp": habilitado, "nombre": nombre})
        resultado = buscar(conn, nombre)
    logger.info("MCP %s: %s", "encendido" if habilitado else "apagado", nombre)
    return resultado
