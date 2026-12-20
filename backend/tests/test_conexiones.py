"""Pantalla Conexiones: cifrado, permisos del usuario y cambios en los perfiles.

Los cambios en agente_app se deshacen: las conexiones reales no se tocan.
"""

import logging
import secrets
from dataclasses import replace

import pytest
from conftest import abrir_perfil
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, ProgrammingError
from test_reglas import MotorDescartable

from app.api import connections as api
from app.api.admin import get_admin_auditor
from app.config import Settings, get_settings, leer_secreto
from app.db import conexiones as db
from app.db.bases import PerfilInvalido, clave_de, conectar, listar_perfiles
from app.db.conexiones import ConexionNueva, ErrorConexion, Prueba, preparar
from app.db.engine import get_app_engine
from app.db.permisos import leer_grants_mysql, permisos_de_escritura, sql_para_lector
from app.main import app
from app.security import cifrado

CLAVE = "clave-de-prueba-larga"
SECRETO = "S3creto-que-no-debe-verse"
client = TestClient(app, headers={"X-Admin-Key": CLAVE})


@pytest.fixture(autouse=True)
def ajustes(monkeypatch):
    activos = get_settings().model_copy(update={
        "admin_enabled": True, "admin_key": SecretStr(CLAVE),
        "connections_key": SecretStr(Fernet.generate_key().decode())})
    monkeypatch.setattr("app.security.admin_access.get_settings", lambda: activos)
    monkeypatch.setattr(cifrado, "get_settings", lambda: activos)
    return activos


@pytest.fixture
def conn(postgres):
    try:
        engine = db.get_connections_engine()
        with engine.connect() as conn:
            yield conn
            conn.rollback()
    except (PerfilInvalido, ProgrammingError):
        pytest.fail("Aplicá database/schema/10_conexiones.sh")
    finally:
        db._olvidar()


@pytest.fixture
def web(conn):
    app.dependency_overrides[api.get_engine] = lambda: MotorDescartable(conn)
    yield client
    app.dependency_overrides.pop(api.get_engine)


@pytest.fixture
def sin_conectar(monkeypatch):
    """Da por buena cualquier conexión, y guarda con qué perfil y contraseña se probó."""
    probadas = []

    def probar(perfil, clave):
        probadas.append((perfil, clave.get_secret_value()))
        return Prueba(True, "Conectada")

    monkeypatch.setattr(db, "probar", probar)
    monkeypatch.setattr(api, "leer_esquema", lambda base: ())
    return probadas


def cuerpo(**cambios):
    return {"label": "Ventas México", "engine": "postgresql", "host": "db.ejemplo.com",
            "port": 5432, "database": "ventas", "schema": None, "user": "lector",
            "password": SECRETO, "currency": "USD", **cambios}


def del_perfil(perfil, **cambios):
    """Los datos de un perfil real, sin su contraseña."""
    return cuerpo(label=perfil.etiqueta, engine=perfil.motor, host=perfil.host,
                  port=perfil.puerto, database=perfil.base, schema=perfil.esquema,
                  user=perfil.usuario, currency=perfil.moneda, password=None, **cambios)


# --- Acceso ------------------------------------------------------------------------------


sin_clave = TestClient(app)


def test_las_de_lectura_no_piden_clave(web, conn, sin_conectar):
    """Ni con el modo administrador apagado."""
    ruta = "/connections"
    assert sin_clave.post(ruta, json=cuerpo()).status_code == 200
    assert "ventas-mexico" in {c["name"] for c in sin_clave.get(ruta).json()["connections"]}
    assert sin_clave.put(f"{ruta}/ventas-mexico", json=cuerpo(database="otra")).status_code == 200
    assert sin_clave.post(f"{ruta}/test", json={"connection": cuerpo()}).json()["ok"]
    assert sin_clave.get(f"{ruta}/ventas-mexico/status").json()["ok"]
    assert sin_clave.put(f"{ruta}/ventas-mexico/active", json={"on": False}).status_code == 200


def test_habilitar_mcp_pide_la_clave(web, conn, ajustes, monkeypatch):
    ruta = "/connections/oracle/mcp"
    assert sin_clave.put(ruta, json={"on": False}).json()["mcp"] is False  # apagar es seguro
    assert sin_clave.put(ruta, json={"on": True}).status_code == 401
    apagado = ajustes.model_copy(update={"admin_enabled": False})
    with monkeypatch.context() as m:
        m.setattr("app.security.admin_access.get_settings", lambda: apagado)
        assert web.put(ruta, json={"on": True}).status_code == 404
    assert not db.buscar(conn, "oracle").perfil.mcp
    assert web.put(ruta, json={"on": True}).json()["mcp"] is True


def test_cambiar_de_base_apaga_mcp(web, conn, sin_conectar):
    """Si no, alcanzaría con editar una habilitada para exponer otra sin la clave."""
    conn.execute(text("UPDATE perfiles SET mcp = true WHERE nombre = 'mysql'"))
    perfil = db.buscar(conn, "mysql").perfil
    datos = del_perfil(perfil)
    assert sin_clave.put("/connections/mysql", json=datos | {"label": "Otra"}).json()["mcp"] is True
    assert sin_clave.put("/connections/mysql", json=datos | {"database": "x"}).json()["mcp"] is False


@pytest.mark.parametrize("metodo, ruta", [
    ("POST", ""), ("POST", "/test"), ("PUT", "/oracle"), ("PUT", "/oracle/active"),
    ("PUT", "/oracle/mcp")])
def test_otro_sitio_no_puede_enviar_pedidos(web, sin_conectar, metodo, ruta):
    def pedir(origen):
        return client.request(metodo, f"/connections{ruta}", json={}, headers={"Origin": origen})

    assert pedir("https://otro-sitio.com").status_code == 403
    assert pedir("null").status_code == 403
    assert pedir("http://testserver").status_code == 422  # pasa, y falla por estar vacío


# --- Demo pública ------------------------------------------------------------------------


@pytest.fixture
def demo(ajustes, monkeypatch):
    en_demo = ajustes.model_copy(update={"demo_mode": True})
    monkeypatch.setattr(api, "get_settings", lambda: en_demo)
    monkeypatch.setattr("app.api.errors.get_settings", lambda: en_demo)


def test_en_la_demo_no_responde_ni_la_lista(web, demo, sin_conectar):
    for metodo, ruta, datos in [
            ("GET", "", None),
            ("POST", "", cuerpo()), ("POST", "/test", {"connection": cuerpo()}),
            ("PUT", "/oracle", cuerpo()), ("GET", "/oracle/status", None),
            ("PUT", "/oracle/active", {"on": False}), ("PUT", "/oracle/mcp", {"on": True})]:
        negada = web.request(metodo, f"/connections{ruta}", json=datos)
        assert negada.status_code == 403 and "versión local" in negada.text
    assert not sin_conectar


def test_los_errores_de_configuracion_no_se_muestran(monkeypatch, caplog):
    def sin_usuario():
        raise PerfilInvalido("Faltan POSTGRES_CONNECTIONS_USER y su contraseña en el archivo .env.")
    monkeypatch.setattr(db, "get_connections_engine", sin_usuario)
    respuesta = client.get("/connections")
    assert respuesta.status_code == 503
    assert "configuración" in respuesta.text
    for interno in ("POSTGRES", ".env", "agente_"):
        assert interno not in respuesta.text
    assert "POSTGRES_CONNECTIONS_USER" in caplog.text  # el detalle queda en el log


def test_render_arranca_en_demo(monkeypatch):
    monkeypatch.delenv("DEMO_MODE", raising=False)
    monkeypatch.setenv("ADMIN_ENABLED", "false")
    assert Settings(_env_file=None, **_minimos()).demo_mode is False
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("DEMO_IP_SALT", "sal-de-prueba-bastante-larga")
    assert Settings(_env_file=None, **_minimos()).demo_mode is True
    # En la demo, el administrador entra sin clave, pero necesita su usuario de base
    monkeypatch.delenv("POSTGRES_ADMIN_USER", raising=False)
    monkeypatch.delenv("POSTGRES_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("ADMIN_KEY", raising=False)
    with pytest.raises(ValidationError, match="POSTGRES_ADMIN_USER"):
        Settings(_env_file=None, **_minimos() | {"admin_enabled": True})
    admin = {"admin_enabled": True, "postgres_admin_user": "x", "postgres_admin_password": "x"}
    assert Settings(_env_file=None, **_minimos() | admin).admin_key is None


def _minimos():
    nombres = ("postgres_audit_user", "postgres_audit_password", "postgres_rules_user",
               "postgres_rules_password", "llm_provider", "llm_model")
    return {n: "x" for n in nombres}


# --- Usuarios que pueden escribir --------------------------------------------------------


@pytest.fixture
def con_escritura(postgres):
    """El dueño de las tablas de prueba: puede escribir, sin ser superusuario."""
    ajustes = get_settings()
    return del_perfil(postgres.perfil) | {
        "label": "Con escritura", "user": ajustes.postgres_admin_user,
        "password": ajustes.postgres_admin_password.get_secret_value()}


def test_solo_para_administrar(web, conn, con_escritura, monkeypatch):
    ruta, app_db = "/connections", MotorDescartable(conn)
    prueba = sin_clave.post(f"{ruta}/test", json={"connection": con_escritura}).json()
    assert (prueba["ok"], prueba["admin_only"]) == (False, True)
    assert any(p.startswith("Modificar tablas") for p in prueba["excess"])

    # Hace falta confirmarlo, y la clave
    sin_confirmar = web.post(ruta, json=con_escritura)
    assert sin_confirmar.status_code == 422 and "modo administrador" in sin_confirmar.text
    confirmada = con_escritura | {"admin_only": True}
    assert sin_clave.post(ruta, json=confirmada).status_code == 401
    creada = web.post(ruta, json=confirmada)
    assert creada.status_code == 200, creada.text
    assert creada.json()["admin_only"] and creada.json()["name"] == "con-escritura"

    # Sin la clave no existe
    assert "con-escritura" not in sin_clave.get(ruta).text
    assert "con-escritura" in web.get(ruta).text
    for metodo, resto, datos in [("GET", "/status", None), ("PUT", "", con_escritura),
                                 ("PUT", "/active", {"on": False}), ("PUT", "/mcp", {"on": False})]:
        assert sin_clave.request(metodo, f"{ruta}/con-escritura{resto}",
                                 json=datos).status_code == 404
    assert web.put(f"{ruta}/con-escritura/mcp", json={"on": True}).status_code == 422

    # El modo consulta y MCP tampoco la ven
    assert "con-escritura" not in {p.nombre for p in listar_perfiles(app_db)}
    app.dependency_overrides[get_app_engine] = lambda: app_db
    app.dependency_overrides[get_admin_auditor] = lambda: lambda registro: None
    monkeypatch.setattr("app.agent.admin.completar", lambda mensajes: "Explicación.")
    try:
        for metodo, url, datos in [
                ("POST", "/execute", {"sql": "SELECT 1"}), ("GET", "/schema", None),
                ("POST", "/ask", {"question": "¿cuántas ventas hay?"}), ("GET", "/health", None),
                ("GET", "/rules", None)]:
            assert web.request(metodo, f"{url}?base=con-escritura", json=datos).status_code == 404
        assert "con-escritura" not in web.get("/databases").text

        # Administrar sí, con la clave
        assert sin_clave.get("/admin/databases").status_code == 401
        assert {d["name"] for d in web.get("/admin/databases").json()} == {
            "postgresql", "con-escritura"}
        propuesta = web.post("/admin/proposals?base=con-escritura", json={
            "request": "prueba", "sql": "UPDATE provincias SET region = region WHERE id = -1"})
        assert propuesta.status_code == 200, propuesta.text
        hecha = web.post(f"/admin/proposals/{propuesta.json()['id']}/approve?base=con-escritura",
                         json={"approved_by": "ana", "confirmation": ""})
        assert hecha.json()["affected_rows"] == 0, hecha.text
    finally:
        app.dependency_overrides.pop(get_app_engine)
        app.dependency_overrides.pop(get_admin_auditor)

    # Con un usuario de lectura vuelve al modo consulta, aunque el pedido diga otra cosa
    clave = leer_secreto("POSTGRES_READONLY_PASSWORD").get_secret_value()
    lectura = confirmada | {"user": "agente_lectura", "password": clave}
    assert web.put(f"{ruta}/con-escritura", json=lectura).json()["admin_only"] is False


def test_guardada_aunque_no_se_lea_su_esquema(web, conn, sin_conectar, monkeypatch):
    class SinPermiso(Exception):
        sqlstate = "42501"

    def denegado(base):
        raise DBAPIError("SELECT", None, SinPermiso("permission denied for table pg_collation"))

    monkeypatch.setattr(api, "leer_esquema", denegado)
    respuesta = sin_clave.post("/connections", json=cuerpo(label="Publica"))
    assert respuesta.status_code == 200
    assert respuesta.json()["warning"] == (
        "El usuario de la base Publica no tiene permiso para esa lectura.")
    assert "pg_collation" not in respuesta.text


def test_no_se_pierde_la_ultima_de_consulta(web, conn, monkeypatch):
    monkeypatch.setattr(db, "probar", lambda *_: Prueba(False, "Escribe.", administrador=True))
    monkeypatch.setattr(api, "leer_esquema", lambda base: ())
    web.post("/connections", json=cuerpo(admin_only=True))
    conn.execute(text("UPDATE perfiles SET activa = nombre IN ('ventas-mexico', 'postgresql')"))
    assert web.put("/connections/postgresql/active", json={"on": False}).status_code == 422
    assert web.put("/connections/ventas-mexico/active", json={"on": False}).status_code == 200


def test_el_perfil_de_administrador_sigue_consultando_con_lectura(web, postgres, con_escritura):
    datos = con_escritura | {"label": "PostgreSQL", "admin_only": True}
    respuesta = web.put("/connections/postgresql", json=datos)
    assert respuesta.status_code == 422 and "uno de solo lectura" in respuesta.text


@pytest.mark.parametrize("sentencia", [
    "DELETE FROM perfiles",
    "UPDATE perfiles SET modo = 'administrador'",
    "INSERT INTO perfiles (nombre, etiqueta, motor, host, puerto, base, usuario, clave_cifrada, "
    "modo) VALUES ('x', 'x', 'postgresql', 'h', 1, 'b', 'u', 'c', 'administrador')",
    "UPDATE perfiles SET solo_administrador = true WHERE nombre = 'x'; DELETE FROM perfiles",
    "SELECT * FROM ejecuciones", "SELECT * FROM reglas", "CREATE TABLE x (id int)"])
def test_el_usuario_de_conexiones_no_puede_nada_mas(conn, sentencia):
    with pytest.raises(ProgrammingError) as error:
        conn.execute(text(sentencia))
    assert error.value.orig.sqlstate == "42501"


# --- Cifrado -----------------------------------------------------------------------------


def test_cifrado_ida_y_vuelta():
    cifrada = cifrado.cifrar(SecretStr("ñandú €"))
    assert "ñandú" not in cifrada
    assert cifrado.descifrar(cifrada).get_secret_value() == "ñandú €"


def test_otra_llave_o_ninguna(ajustes, monkeypatch, postgres):
    perfil = replace(postgres.perfil, clave_env=None, clave_cifrada=cifrado.cifrar(
        SecretStr(SECRETO)))
    assert clave_de(perfil).get_secret_value() == SECRETO
    assert perfil.clave_cifrada not in repr(perfil)
    for llave, mensaje in [(Fernet.generate_key().decode(), "CONNECTIONS_KEY cambió"),
                           ("corta", "no es una llave válida"), ("", "Falta CONNECTIONS_KEY")]:
        otros = ajustes.model_copy(update={"connections_key": SecretStr(llave)})
        monkeypatch.setattr(cifrado, "get_settings", lambda otros=otros: otros)
        with pytest.raises(PerfilInvalido, match=mensaje):
            clave_de(perfil)


# --- Alta y cambios ----------------------------------------------------------------------


def test_crear(web, conn, sin_conectar, caplog):
    caplog.set_level(logging.DEBUG)
    respuesta = web.post("/connections", json=cuerpo())
    assert respuesta.status_code == 200, respuesta.text
    creada = respuesta.json()
    assert creada["name"] == "ventas-mexico"
    assert (creada["active"], creada["mcp"], creada["admin"]) == (True, False, False)
    assert creada["password_in"] == "encrypted"
    guardada = conn.execute(text("SELECT * FROM perfiles WHERE nombre = 'ventas-mexico'")).one()
    assert guardada.clave_env is None and SECRETO not in str(guardada)
    assert cifrado.descifrar(guardada.clave_cifrada).get_secret_value() == SECRETO
    # Ni la contraseña ni su versión cifrada salen de la API o llegan al log
    todo = respuesta.text + web.get("/connections").text + caplog.text
    assert SECRETO not in todo and guardada.clave_cifrada not in todo
    repetida = web.post("/connections", json=cuerpo(label="ventas méxico"))
    assert repetida.status_code == 422


def test_si_la_prueba_falla_no_se_guarda(web, conn, monkeypatch):
    monkeypatch.setattr(db, "probar", lambda *_: Prueba(False, "Puede escribir.", sobran=("Borrar",)))
    respuesta = web.post("/connections", json=cuerpo())
    assert respuesta.status_code == 422
    assert respuesta.json()["detail"]["message"] == "Puede escribir. Puede: Borrar."
    assert "ventas-mexico" not in {c.perfil.nombre for c in db.listar(conn)}


def test_editar_conserva_o_cambia_la_contrasena(web, conn, sin_conectar):
    web.post("/connections", json=cuerpo())
    ruta = "/connections/ventas-mexico"
    assert web.put(ruta, json=cuerpo(database="otra", password="")).json()["database"] == "otra"
    assert sin_conectar[-1][1] == SECRETO
    assert web.put(ruta, json=cuerpo(user="otro", password="nueva")).status_code == 200
    assert clave_de(db.buscar(conn, "ventas-mexico").perfil).get_secret_value() == "nueva"


@pytest.mark.parametrize("cambio", [
    {"host": "atacante.com"}, {"port": 9999}, {"user": "otro"}, {"engine": "mysql"}])
def test_la_contrasena_guardada_no_viaja_a_otro_destino(web, sin_conectar, cambio):
    web.post("/connections", json=cuerpo())
    antes = len(sin_conectar)
    datos = cuerpo(password=None, **cambio)
    assert web.put("/connections/ventas-mexico", json=datos).status_code == 422
    prueba = web.post("/connections/test",
                      json={"connection": datos, "name": "ventas-mexico"})
    assert prueba.status_code == 422 and "contraseña" in prueba.text
    assert len(sin_conectar) == antes


def test_el_perfil_de_administrador_no_cambia_de_destino(postgres):
    """Su contraseña de administrador sale de .env: iría a parar al servidor nuevo."""
    assert postgres.perfil.modo == "administrador"
    for cambio in ({"host": "atacante.com"}, {"port": 9999}, {"database": "otra"}):
        datos = ConexionNueva(**{**del_perfil(postgres.perfil), "password": "x", **cambio})
        with pytest.raises(ErrorConexion, match="modo administrador"):
            preparar(datos, postgres.perfil)


def test_los_perfiles_de_env_siguen_funcionando(web, conn, postgres):
    datos = del_perfil(postgres.perfil) | {"label": "Postgres local"}
    respuesta = web.put("/connections/postgresql", json=datos)
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["password_in"] == "env"
    assert db.buscar(conn, "postgresql").perfil.clave_env == "POSTGRES_READONLY_PASSWORD"


def test_activar_desactivar_y_mcp(web, conn):
    ruta = "/connections"
    assert web.put(f"{ruta}/oracle/mcp", json={"on": True}).json()["mcp"] is True
    apagada = web.put(f"{ruta}/oracle/active", json={"on": False}).json()
    assert (apagada["active"], apagada["mcp"]) == (False, False)
    assert "oracle" not in {p.nombre for p in listar_perfiles(MotorDescartable(conn))}
    assert web.put(f"{ruta}/oracle/mcp", json={"on": True}).status_code == 422
    encendida = web.put(f"{ruta}/oracle/active", json={"on": True}).json()
    assert (encendida["active"], encendida["mcp"]) == (True, False)
    assert web.put(f"{ruta}/no-existe/active", json={"on": False}).status_code == 404


def test_no_se_desactiva_la_ultima(web, conn):
    conn.execute(text("UPDATE perfiles SET activa = (nombre = 'mysql')"))
    respuesta = web.put("/connections/mysql/active", json={"on": False})
    assert respuesta.status_code == 422 and "única" in respuesta.text


# --- Lo que escribe el usuario -----------------------------------------------------------


@pytest.mark.parametrize("cambio", [
    {"host": "a.com,b.com"}, {"host": "/var/run"}, {"host": "a.com;TrustServerCertificate=yes"},
    {"host": "http://a.com"}, {"host": "a.com?sslmode=disable"}, {"host": ""}, {"port": 0},
    {"port": 70000}, {"database": "x;UID=sa"}, {"database": 'x" y'}, {"schema": 'a" -c x=1'},
    {"schema": "a b"}, {"user": " "}, {"user": "a\nb"}, {"password": "a\x00b"}, {"label": "¿?"},
    {"currency": "colones"}, {"engine": "sqlite"}])
def test_datos_invalidos(cambio):
    with pytest.raises(ValidationError):
        ConexionNueva(**cuerpo(**cambio))


def test_un_pedido_invalido_no_repite_la_contrasena(web):
    incompleto = cuerpo(port="x")
    del incompleto["host"]
    respuesta = web.post("/connections", json=incompleto)
    assert respuesta.status_code == 422 and SECRETO not in respuesta.text


def test_aceptar_sin_cifrar(postgres, monkeypatch):
    usadas = []
    monkeypatch.setattr("app.db.bases.create_engine",
                        lambda url, **extra: usadas.append((url, extra["connect_args"])))
    for motor in ("postgresql", "mysql", "sqlserver"):
        conectar(replace(postgres.perfil, motor=motor, host="db.ejemplo.com", sin_cifrar=True),
                 "u", SecretStr("c"))
    pg, my, ms = usadas
    assert pg[1]["sslmode"] == "prefer" and "ssl" not in my[1]
    assert ms[0].query["TrustServerCertificate"] == "yes"
    remota = replace(postgres.perfil, host="db.ejemplo.com")
    assert db.riesgo_de_red(remota) is None
    assert "legibles" in db.riesgo_de_red(replace(remota, sin_cifrar=True))
    assert "certificado" in db.riesgo_de_red(replace(remota, motor="sqlserver", sin_cifrar=True))
    assert "Oracle" in db.riesgo_de_red(replace(remota, motor="oracle"))
    assert db.riesgo_de_red(replace(postgres.perfil, sin_cifrar=True)) is None  # local


def test_sin_cifrar_se_guarda_y_se_avisa(web, conn, sin_conectar):
    creada = sin_clave.post("/connections", json=cuerpo(unencrypted=True)).json()
    assert creada["unencrypted"] and "legibles" in creada["network_risk"]
    assert sin_conectar[-1][0].sin_cifrar
    assert sin_clave.post("/connections", json=cuerpo(label="Otra")).json()["network_risk"] is None


def test_fuera_de_esta_maquina_se_exige_cifrado(postgres, monkeypatch):
    usadas = []
    monkeypatch.setattr("app.db.bases.create_engine",
                        lambda url, **extra: usadas.append((url, extra["connect_args"])))
    for motor in ("postgresql", "mysql", "sqlserver"):
        for host in ("db.ejemplo.com", "127.0.0.1"):
            conectar(replace(postgres.perfil, motor=motor, host=host), "u", SecretStr("c"))
    pg, pg_local, my, my_local, ms, ms_local = usadas
    assert pg[1]["sslmode"] == "require" and "sslmode" not in pg_local[1]
    assert "ssl" in my[1] and "ssl" not in my_local[1]
    assert ms[0].query["TrustServerCertificate"] == "no"
    assert ms_local[0].query["TrustServerCertificate"] == "yes"


# --- Permisos y errores, en los motores encendidos ----------------------------------------


@pytest.fixture(params=["postgresql", "oracle", "mysql", "sqlserver"])
def base(request):
    return abrir_perfil(request.param)


def test_los_usuarios_de_prueba_solo_leen(base):
    prueba = db.probar(base.perfil, clave_de(base.perfil))
    assert prueba.ok, prueba
    assert "solo lectura" in prueba.mensaje


DUENOS = {"postgresql": ("POSTGRES_USER", "POSTGRES_PASSWORD"),
          "oracle": ("pura_vida", "ORACLE_PASSWORD"), "mysql": ("root", "MYSQL_ROOT_PASSWORD"),
          "sqlserver": ("sa", "MSSQL_SA_PASSWORD")}


def test_un_usuario_que_puede_escribir_se_rechaza(base):
    usuario, variable = DUENOS[base.perfil.motor]
    if usuario.isupper():
        usuario = leer_secreto(usuario).get_secret_value()
    prueba = db.probar(replace(base.perfil, usuario=usuario), leer_secreto(variable))
    assert not prueba.ok and not prueba.administrador and prueba.sobran, prueba
    assert prueba.solucion
    motivo = "superusuarios" if base.perfil.motor == "postgresql" else "solo PostgreSQL"
    assert motivo in prueba.mensaje


def test_clave_y_base_equivocadas(base):
    mala = db.probar(base.perfil, SecretStr("incorrecta"))
    assert mala.mensaje == "El usuario o la contraseña no son correctos."
    otra = db.probar(replace(base.perfil, base="no_existe"), clave_de(base.perfil))
    assert not otra.ok and "base" in otra.mensaje, otra


def test_servidor_apagado(postgres):
    prueba = db.probar(replace(postgres.perfil, puerto=1), clave_de(postgres.perfil))
    assert "No se pudo llegar al servidor" in prueba.mensaje


def test_esquema_de_postgresql(postgres):
    prueba = db.probar(replace(postgres.perfil, esquema="otro"), clave_de(postgres.perfil))
    assert "no ve ninguna tabla" in prueba.mensaje


@pytest.fixture
def rol(postgres):
    """Un usuario nuevo en la base de prueba, que se borra al final."""
    dueno = conectar(postgres.perfil, leer_secreto("POSTGRES_USER").get_secret_value(),
                     leer_secreto("POSTGRES_PASSWORD"))
    nombre, clave = "prueba_conexiones", secrets.token_hex(8)
    base = postgres.perfil.base
    with dueno.begin() as conn:
        conn.execute(text(f"DROP ROLE IF EXISTS {nombre}"))
        conn.execute(text(f"CREATE ROLE {nombre} LOGIN PASSWORD '{clave}'"))
        conn.execute(text(f"GRANT CONNECT ON DATABASE {base} TO {nombre}"))
        conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {nombre}"))
        conn.execute(text(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {nombre}"))

    def con(permiso):
        with dueno.begin() as conn:
            conn.execute(text(f"GRANT {permiso} TO {nombre}"))
        engine = conectar(postgres.perfil, nombre, SecretStr(clave))
        try:
            with engine.connect() as conn:
                return permisos_de_escritura(conn, "postgresql")
        finally:
            engine.dispose()

    yield con
    with dueno.begin() as conn:
        conn.execute(text(f"DROP OWNED BY {nombre}"))
        conn.execute(text(f"DROP ROLE {nombre}"))
    dueno.dispose()


@pytest.mark.parametrize("permiso, problema", [
    ("SELECT ON pagos", None),
    ("INSERT ON pagos", "Modificar tablas: pagos"),
    ("UPDATE (monto) ON pagos", "Modificar tablas: pagos"),
    ("CREATE ON SCHEMA public", "Crear objetos en los esquemas: public"),
    ("USAGE ON SEQUENCE pagos_id_seq", "Avanzar secuencias: pagos_id_seq"),
    ("pg_write_all_data", "Rol pg_write_all_data"),
])
def test_permisos_de_postgresql(rol, permiso, problema):
    problemas = rol(permiso)
    assert (problema in problemas) if problema else problemas == []


# Un usuario que solo lee, más un permiso de sobra. Se crea en la base de prueba y se borra
OTROS = {
    "oracle": ("GRANT CREATE SESSION, SELECT ANY TABLE TO {u}", "DROP USER {u} CASCADE",
               "CREATE USER {u} IDENTIFIED BY \"{c}\"", "system", [
        (None, None), ("GRANT UPDATE (monto) ON pura_vida.pagos TO {u}", "Modificar tablas: PAGOS"),
        ("GRANT DELETE ON pura_vida.pagos TO {u}", "Modificar tablas: PAGOS"),
        ("GRANT CREATE TABLE TO {u}", "Permisos de sistema: CREATE TABLE")]),
    "mysql": ("GRANT SELECT ON pura_vida.* TO {u}", "DROP USER {u}",
              "CREATE USER {u} IDENTIFIED BY '{c}'", "root", [
        (None, None), ("GRANT UPDATE (monto) ON pura_vida.pagos TO {u}", "En pura_vida.pagos: UPDATE"),
        ("GRANT FILE ON *.* TO {u}", "En *.*: FILE")]),
    "sqlserver": ("CREATE USER {u} FOR LOGIN {u}; GRANT SELECT ON SCHEMA::dbo TO {u}",
                  "DECLARE @s nvarchar(max) = ''; "
                  "SELECT @s += CONCAT('KILL ', session_id, ';') FROM sys.dm_exec_sessions "
                  "WHERE login_name = '{u}'; EXEC (@s); DROP USER {u}; DROP LOGIN {u}",
                  "CREATE LOGIN {u} WITH PASSWORD = '{c}', CHECK_POLICY = OFF", "sa", [
        (None, None), ("GRANT UPDATE ON dbo.pagos (monto) TO {u}", "Modificar tablas: pagos"),
        ("GRANT INSERT ON dbo.pagos TO {u}", "Modificar tablas: pagos"),
        ("ALTER ROLE db_datawriter ADD MEMBER {u}", "Modificar tablas: categorias"),
        ("GRANT EXECUTE TO {u}", "Permisos en la base: EXECUTE")]),
}


@pytest.mark.parametrize("motor, permiso, problema", [
    (motor, *caso) for motor, (*_, casos) in OTROS.items() for caso in casos])
def test_permisos_de_los_otros_motores(motor, permiso, problema):
    base = abrir_perfil(motor)
    leer, borrar, crear, dueno, _ = OTROS[motor]
    u, c = "prueba_conexiones", secrets.token_hex(10)
    admin = conectar(base.perfil, dueno, leer_secreto(DUENOS[motor][1]))

    def correr(*sentencias):
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            for sentencia in sentencias:
                conn.exec_driver_sql(sentencia.format(u=u, c=c))

    correr(crear)
    lector = conectar(base.perfil, u, SecretStr(c))
    try:
        correr(leer, *([permiso] if permiso else []))
        with lector.connect() as conn:
            problemas = permisos_de_escritura(conn, motor)
    finally:
        lector.dispose()
        correr(borrar)
        admin.dispose()
    if problema is None:
        assert problemas == []
    else:
        assert any(p.startswith(problema) for p in problemas), problemas


def test_grants_de_mysql():
    lector = "`u`@`%`"
    assert leer_grants_mysql([
        f"GRANT USAGE ON *.* TO {lector}", f"GRANT SELECT, SHOW VIEW ON `v`.* TO {lector}",
        f"GRANT SELECT (`a`, `insert`) ON `v`.`t` TO {lector}",
        f"GRANT `rol`@`%` TO {lector}"]) == []
    assert leer_grants_mysql([f"GRANT SELECT, INSERT (`a`), DELETE ON `v`.* TO {lector}"]) == [
        "En v.*: DELETE, INSERT"]
    assert leer_grants_mysql([f"GRANT ALL PRIVILEGES ON `v`.* TO {lector} WITH GRANT OPTION"])


@pytest.mark.parametrize("motor", ["postgresql", "oracle", "mysql", "sqlserver"])
def test_siempre_hay_un_ejemplo_de_usuario(motor):
    assert "lector" in sql_para_lector(motor, "ventas", None)
