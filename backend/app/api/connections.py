"""Pantalla Conexiones. Todo exige la clave de administrador, y nada devuelve una contraseña."""

from collections.abc import Callable
from typing import Annotated, Literal, TypeVar

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import Engine
from sqlalchemy.exc import DBAPIError

from app.api.errors import http_error
from app.api.status import sin_conexion
from app.db import conexiones as db
from app.db.bases import PerfilInvalido, abrir, clave_de
from app.db.conexiones import Conexion, ConexionNueva, ErrorConexion, NoExiste, Prueba
from app.db.schema import leer_esquema
from app.security.admin_access import exigir_administrador
from app.security.cifrado import ErrorCifrado

router = APIRouter(prefix="/admin/connections", dependencies=[Depends(exigir_administrador)])
T = TypeVar("T")


def get_engine() -> Engine:
    try:
        return db.get_connections_engine()
    except PerfilInvalido as error:
        raise http_error(503, str(error)) from error


ConnectionsEngine = Annotated[Engine, Depends(get_engine)]


class ConnectionInfo(BaseModel):
    name: str
    label: str
    engine: str
    host: str
    port: int
    database: str
    schema_name: str | None = Field(serialization_alias="schema")
    user: str
    currency: str | None
    password_in: Literal["env", "encrypted"]
    active: bool
    mcp: bool
    # Permite el modo administrador: su destino no se cambia desde la web
    admin: bool


class TestResult(BaseModel):
    ok: bool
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
        admin=p.modo == "administrador")


def _resultado(prueba: Prueba) -> TestResult:
    return TestResult(ok=prueba.ok, message=prueba.mensaje, excess=list(prueba.sobran),
                      fix_sql=prueba.solucion, notice=prueba.aviso)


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


def _guardada(engine: Engine, nombre: str) -> Conexion:
    with engine.connect() as conn:
        return db.buscar(conn, nombre)


@router.get("")
def connections(engine: ConnectionsEngine) -> list[ConnectionInfo]:
    def leer() -> list[ConnectionInfo]:
        with engine.connect() as conn:
            return [_info(c) for c in db.listar(conn)]

    return _traducir(leer)


@router.post("/test")
def test(body: TestRequest, engine: ConnectionsEngine) -> TestResult:
    """Prueba lo escrito en el formulario, sin guardarlo."""
    def probar() -> TestResult:
        actual = _guardada(engine, body.name).perfil if body.name else None
        return _resultado(db.probar(*db.preparar(body.connection, actual)))

    return _traducir(probar)


@router.get("/{name}/status")
def status(name: str, engine: ConnectionsEngine) -> TestResult:
    """Cómo está una conexión guardada. Se pide una por una: las apagadas demoran."""
    def probar() -> TestResult:
        perfil = _guardada(engine, name).perfil
        return _resultado(db.probar(perfil, clave_de(perfil)))

    return _traducir(probar)


def _guardar(guardar: Callable[[], Conexion]) -> ConnectionInfo:
    def accion() -> ConnectionInfo:
        conexion = guardar()
        if conexion.activa:
            leer_esquema(abrir(conexion.perfil))  # queda lista para preguntar y explorar
        return _info(conexion)

    return _traducir(accion)


@router.post("")
def create(body: ConexionNueva, engine: ConnectionsEngine) -> ConnectionInfo:
    return _guardar(lambda: db.crear(engine, body))


@router.put("/{name}")
def update(name: str, body: ConexionNueva, engine: ConnectionsEngine) -> ConnectionInfo:
    return _guardar(lambda: db.cambiar(engine, name, body))


@router.put("/{name}/active")
def set_active(name: str, body: Switch, engine: ConnectionsEngine) -> ConnectionInfo:
    return _info(_traducir(lambda: db.activar(engine, name, body.on)))


@router.put("/{name}/mcp")
def set_mcp(name: str, body: Switch, engine: ConnectionsEngine) -> ConnectionInfo:
    return _info(_traducir(lambda: db.habilitar_mcp(engine, name, body.on)))
