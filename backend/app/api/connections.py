"""Pantalla Conexiones. Nada devuelve una contraseña.

Las bases con usuario de solo lectura se manejan sin clave. La de administrador hace falta para
todo lo que toque una base con permisos de escritura y para habilitar MCP, que envía resultados a
un asistente externo.
"""

from collections.abc import Callable
from typing import Annotated, Literal, TypeVar
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import Engine, literal, select
from sqlalchemy.exc import DBAPIError

from app.api.errors import http_error
from app.api.status import DatabaseInfo, PerfilesDep, describir, elegir_base, sin_conexion
from app.config import get_settings
from app.db import conexiones as db
from app.db import disponibles
from app.db.bases import PerfilInvalido, abrir, clave_de
from app.db.conexiones import Conexion, ConexionNueva, ErrorConexion, NoExiste, Prueba
from app.db.schema import leer_esquema
from app.security.admin_access import exigir_administrador
from app.security.cifrado import ErrorCifrado


def mismo_sitio(request: Request) -> None:
    """Sin clave, otra página abierta en el navegador podría enviar un pedido a esta API."""
    origen = request.headers.get("origin")
    if origen and urlsplit(origen).netloc != request.headers.get("host"):
        raise http_error(403, "Ese pedido viene de otro sitio.")


def fuera_de_la_demo() -> None:
    if get_settings().demo_mode:
        raise http_error(403, "Disponible en la versión local.")


# La lista es lo único que responde en la demo
lista = APIRouter(prefix="/connections")
router = APIRouter(prefix="/connections",
                   dependencies=[Depends(fuera_de_la_demo), Depends(mismo_sitio)])
T = TypeVar("T")


def get_engine() -> Engine:
    try:
        return db.get_connections_engine()
    except PerfilInvalido as error:
        raise http_error(503, str(error)) from error


ConnectionsEngine = Annotated[Engine, Depends(get_engine)]
AdminKey = Annotated[str, Header(alias="X-Admin-Key")]


class ConnectionInfo(BaseModel):
    name: str
    label: str
    engine: str
    # Vacíos en la demo: no se muestran los servidores
    host: str
    port: int
    database: str
    schema_name: str | None = Field(serialization_alias="schema")
    user: str
    currency: str | None
    password_in: Literal["env", "encrypted"]
    active: bool
    mcp: bool
    # Se consulta en modo lectura y además permite el modo administrador, con el usuario de .env
    admin: bool
    # Su usuario puede escribir: no se usa en modo consulta
    admin_only: bool
    unencrypted: bool
    # Qué puede ver alguien en la red, si la conexión no va cifrada
    network_risk: str | None
    # Al guardar: quedó guardada, pero no se pudo leer su esquema
    warning: str | None = None


class ConnectionList(BaseModel):
    demo: bool
    admin_enabled: bool
    connections: list[ConnectionInfo]


class TestResult(BaseModel):
    ok: bool  # sirve para el modo consulta
    admin_only: bool  # puede escribir: solo sirve para el modo administrador
    message: str
    excess: list[str]
    fix_sql: str | None
    notice: str | None


class TestRequest(BaseModel):
    connection: ConexionNueva
    # Al editar: permite probar con la contraseña guardada
    name: str | None = Field(default=None, max_length=40)


class Switch(BaseModel):
    on: bool


def _info(conexion: Conexion) -> ConnectionInfo:
    p = conexion.perfil
    return ConnectionInfo(
        name=p.nombre, label=p.etiqueta, engine=p.motor, host=p.host, port=p.puerto,
        database=p.base, schema_name=p.esquema, user=p.usuario, currency=p.moneda,
        password_in="env" if p.clave_env else "encrypted", active=conexion.activa, mcp=p.mcp,
        admin=p.modo == "administrador", admin_only=p.solo_administrador,
        unencrypted=p.sin_cifrar, network_risk=db.riesgo_de_red(p))


def _resultado(prueba: Prueba) -> TestResult:
    return TestResult(ok=prueba.ok, admin_only=prueba.administrador, message=prueba.mensaje,
                      excess=list(prueba.sobran), fix_sql=prueba.solucion, notice=prueba.aviso)


def _traducir(accion: Callable[[], T]) -> T:
    try:
        return accion()
    except NoExiste as error:
        raise http_error(404, str(error)) from error
    except ErrorConexion as error:
        raise http_error(422, str(error)) from error
    except (ErrorCifrado, PerfilInvalido) as error:
        raise http_error(503, str(error)) from error
    except DBAPIError as error:
        raise sin_conexion(error) from error


def _tiene_clave(clave: str) -> bool:
    try:
        exigir_administrador(clave)
    except HTTPException:
        return False
    return True


def _guardada(engine: Engine, nombre: str, clave: str) -> Conexion:
    """Sin la clave, una base de administrador responde igual que una que no existe."""
    def leer() -> Conexion:
        with engine.connect() as conn:
            conexion = db.buscar(conn, nombre)
        if conexion.perfil.solo_administrador and not _tiene_clave(clave):
            raise NoExiste(db.NO_EXISTE)
        return conexion

    return _traducir(leer)


@lista.get("")
def connections(engine: ConnectionsEngine, x_admin_key: AdminKey = "") -> ConnectionList:
    settings = get_settings()
    con_clave = _tiene_clave(x_admin_key)

    def leer() -> list[ConnectionInfo]:
        with engine.connect() as conn:
            return [_info(c) for c in db.listar(conn)
                    if con_clave or not c.perfil.solo_administrador]

    visibles = _traducir(leer)
    if settings.demo_mode:
        oculto = {"host": "", "port": 0, "database": "", "user": "", "schema_name": None,
                  "network_risk": None}
        visibles = [c.model_copy(update=oculto) for c in visibles]
    return ConnectionList(demo=settings.demo_mode, admin_enabled=settings.admin_enabled,
                          connections=visibles)


@router.post("/test")
def test(body: TestRequest, engine: ConnectionsEngine, x_admin_key: AdminKey = "") -> TestResult:
    """Prueba lo escrito en el formulario, sin guardarlo."""
    actual = _guardada(engine, body.name, x_admin_key).perfil if body.name else None
    return _traducir(lambda: _resultado(db.probar(*db.preparar(body.connection, actual))))


@router.get("/{name}/status")
def status(name: str, engine: ConnectionsEngine, x_admin_key: AdminKey = "") -> TestResult:
    """Cómo está una conexión guardada. Se pide una por una: las apagadas demoran."""
    perfil = _guardada(engine, name, x_admin_key).perfil
    return _traducir(lambda: _resultado(db.probar(perfil, clave_de(perfil))))


def _guardar(guardar: Callable[[], Conexion]) -> ConnectionInfo:
    conexion = _traducir(guardar)
    info = _info(conexion)
    if conexion.activa and not conexion.perfil.solo_administrador:
        try:
            leer_esquema(abrir(conexion.perfil))  # queda lista para preguntar y explorar
        except DBAPIError as error:
            # Ya quedó guardada: el fallo es de la base conectada, no del guardado
            info.warning = sin_conexion(error, conexion.perfil.etiqueta).detail
    return info


@lista.post("/{name}/use", dependencies=[Depends(mismo_sitio)])
def use(name: str, perfiles: PerfilesDep) -> DatabaseInfo:
    """Pasa a esa base y cierra las conexiones de las demás, que quedan en pausa.

    No borra nada: perfiles, reglas, historial y auditoría quedan como estaban. Va también en la
    demo: solo cambia qué base se mira.
    """
    elegido = next((p for p in perfiles if p.nombre == name), None)
    if elegido is None:
        raise http_error(404, "Esa base no está activa para preguntar.")
    base = elegir_base(perfiles, name)
    try:
        with base.engine.connect() as conn:
            conn.execute(select(literal(1))).scalar_one()
    except DBAPIError as error:
        disponibles.marcar(name, False)
        raise sin_conexion(error, elegido.etiqueta) from error
    disponibles.marcar(name, True)
    for perfil in perfiles:
        if perfil.nombre != name:
            try:
                abrir(perfil).engine.dispose()
            except PerfilInvalido:
                pass  # nunca se abrió: le falta la contraseña
    return describir([elegido])[0]


@router.post("")
def create(body: ConexionNueva, engine: ConnectionsEngine,
           x_admin_key: AdminKey = "") -> ConnectionInfo:
    if body.solo_administrador:
        exigir_administrador(x_admin_key)
    return _guardar(lambda: db.crear(engine, body))


@router.put("/{name}")
def update(name: str, body: ConexionNueva, engine: ConnectionsEngine,
           x_admin_key: AdminKey = "") -> ConnectionInfo:
    _guardada(engine, name, x_admin_key)
    if body.solo_administrador:
        exigir_administrador(x_admin_key)
    return _guardar(lambda: db.cambiar(engine, name, body))


@router.put("/{name}/active")
def set_active(name: str, body: Switch, engine: ConnectionsEngine,
               x_admin_key: AdminKey = "") -> ConnectionInfo:
    _guardada(engine, name, x_admin_key)
    return _info(_traducir(lambda: db.activar(engine, name, body.on)))


@router.put("/{name}/mcp")
def set_mcp(name: str, body: Switch, engine: ConnectionsEngine,
            x_admin_key: AdminKey = "") -> ConnectionInfo:
    if body.on:  # apagarlo no expone nada
        exigir_administrador(x_admin_key)
    _guardada(engine, name, x_admin_key)
    return _info(_traducir(lambda: db.habilitar_mcp(engine, name, body.on)))
