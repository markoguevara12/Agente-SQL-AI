"""Permisos reales del usuario de auditoría. Todo se deshace: no quedan registros de prueba."""

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, OperationalError

from app.db.engine import get_audit_engine
from app.security.audit import ErrorAuditoria, Registro, crear_auditor, insertar


@pytest.fixture
def conn(engine):
    try:
        conn = get_audit_engine().connect()
    except OperationalError:
        pytest.fail("Falta el usuario de auditoría: aplicá database/schema/03_auditoria.sh")
    with conn:
        yield conn
        conn.rollback()


def sqlstate(conn, sentencia):
    with pytest.raises(DBAPIError) as error:
        conn.execute(text(sentencia))
    return error.value.orig.sqlstate


@pytest.mark.parametrize("registro", [
    Registro("¿Cuántas ventas?", "ejecutada", sql="SELECT 1", duracion_ms=5, filas=1),
    Registro("'); DROP TABLE auditoria.ejecuciones; --", "rechazada", error="motivo"),
    Registro("con carácter nulo \x00", "error"),
    Registro("crear índice", "ejecutada", modo="administrador", aprobado_por="ana",
             propuesta_id="00000000-0000-0000-0000-000000000001"),
    Registro("crear índice", "propuesta", modo="administrador"),
])
def test_puede_insertar(conn, registro):
    insertar(conn, registro)


@pytest.mark.parametrize("estado", ["aprobada", "ejecutada"])
def test_modo_administrador_exige_aprobacion(conn, estado):
    with pytest.raises(DBAPIError) as error:
        insertar(conn, Registro("crear índice", estado, modo="administrador"))
    assert error.value.orig.sqlstate == "23514"  # check_violation


@pytest.mark.parametrize("sentencia", [
    "SELECT * FROM auditoria.ejecuciones",
    "UPDATE auditoria.ejecuciones SET error = NULL",
    "DELETE FROM auditoria.ejecuciones",
    "TRUNCATE auditoria.ejecuciones",
    "DROP TABLE auditoria.ejecuciones",
    "SELECT * FROM public.ventas",
])
def test_solo_puede_insertar(conn, sentencia):
    assert sqlstate(conn, sentencia) == "42501"


def test_el_usuario_de_consulta_no_ve_la_auditoria(engine):
    with engine.connect() as conn:
        assert sqlstate(conn, "SELECT * FROM auditoria.ejecuciones") == "42501"


def test_si_no_se_puede_registrar_avisa():
    caida = create_engine("postgresql+psycopg://x:x@127.0.0.1:1/x",
                          connect_args={"connect_timeout": 2})
    with pytest.raises(ErrorAuditoria):
        crear_auditor(caida)(Registro("hola", "ejecutada"))
