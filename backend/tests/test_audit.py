"""Permisos reales del usuario de auditoría. Todo se deshace: no quedan registros de prueba."""

from dataclasses import replace

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, OperationalError

from app.config import get_settings, leer_secreto
from app.db.bases import conectar
from app.db.engine import get_app_engine
from app.security.audit import ErrorAuditoria, Registro, crear_auditor, insertar


@pytest.fixture
def conn(engine):
    try:
        conn = get_app_engine().connect()
    except OperationalError:
        pytest.fail("Falta el usuario de auditoría: aplicá database/schema/03_base_app.sh")
    with conn:
        yield conn
        conn.rollback()


def sqlstate(conn, sentencia):
    with pytest.raises(DBAPIError) as error:
        conn.execute(text(sentencia))
    return error.value.orig.sqlstate


@pytest.mark.parametrize("registro", [
    Registro("¿Cuántas ventas?", "ejecutada", sql="SELECT 1", duracion_ms=5, filas=1),
    Registro("'); DROP TABLE ejecuciones; --", "rechazada", error="motivo"),
    Registro("con carácter nulo \x00", "error"),
    Registro("crear índice", "ejecutada", modo="administrador", aprobado_por="ana",
             propuesta_id="00000000-0000-0000-0000-000000000001"),
    Registro("crear índice", "propuesta", modo="administrador"),
])
def test_puede_insertar(conn, registro):
    insertar(conn, registro, "prueba", "web")


@pytest.mark.parametrize("estado", ["aprobada", "ejecutada"])
def test_modo_administrador_exige_aprobacion(conn, estado):
    with pytest.raises(DBAPIError) as error:
        insertar(conn, Registro("crear índice", estado, modo="administrador"), "prueba", "web")
    assert error.value.orig.sqlstate == "23514"  # check_violation


def test_por_mcp_solo_existe_el_modo_consulta(conn):
    insertar(conn, Registro("¿Cuántas ventas?", "ejecutada", sql="SELECT 1"), "prueba", "mcp")
    with pytest.raises(DBAPIError) as error:
        insertar(conn, Registro("crear índice", "propuesta", modo="administrador"), "prueba", "mcp")
    assert error.value.orig.sqlstate == "23514"  # check_violation


@pytest.mark.parametrize("sentencia", [
    "SELECT * FROM ejecuciones",
    "UPDATE ejecuciones SET error = NULL",
    "DELETE FROM ejecuciones",
    "TRUNCATE ejecuciones",
    "DROP TABLE ejecuciones",
    "UPDATE perfiles SET usuario = 'pura_vida_owner'",
    "UPDATE perfiles SET mcp = true",
    "INSERT INTO perfiles (nombre) VALUES ('x')",
])
def test_solo_puede_insertar(conn, sentencia):
    assert sqlstate(conn, sentencia) == "42501"


def test_los_usuarios_de_la_empresa_no_entran_a_la_base_de_la_app(postgres):
    perfil = replace(postgres.perfil, base=get_settings().app_db)
    admin = get_settings()
    for usuario, clave in ((perfil.usuario, leer_secreto(perfil.clave_env)),
                           (admin.postgres_admin_user, admin.postgres_admin_password)):
        with pytest.raises(OperationalError, match="permission denied"):
            conectar(perfil, usuario, clave).connect()


def test_el_usuario_de_la_app_no_entra_a_la_base_de_la_empresa(postgres):
    settings = get_settings()
    with pytest.raises(OperationalError, match="permission denied"):
        conectar(postgres.perfil, settings.postgres_audit_user,
                 settings.postgres_audit_password).connect()


def test_si_no_se_puede_registrar_avisa():
    caida = create_engine("postgresql+psycopg://x:x@127.0.0.1:1/x",
                          connect_args={"connect_timeout": 2})
    with pytest.raises(ErrorAuditoria):
        crear_auditor(caida, "prueba", "web")(Registro("hola", "ejecutada"))
