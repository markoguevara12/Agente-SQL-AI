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
from app.config import get_settings, leer_secreto
from app.db import conexiones as db
from app.db.bases import PerfilInvalido, clave_de, conectar, listar_perfiles
from app.db.conexiones import ConexionNueva, ErrorConexion, Prueba, preparar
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


@pytest.mark.parametrize("metodo, ruta", [
    ("GET", ""), ("POST", ""), ("POST", "/test"), ("PUT", "/postgresql"),
    ("GET", "/postgresql/status"), ("PUT", "/postgresql/active"), ("PUT", "/postgresql/mcp")])
def test_todo_exige_la_clave_de_administrador(metodo, ruta, ajustes, monkeypatch):
    url = f"/admin/connections{ruta}"
    assert TestClient(app).request(metodo, url, json=cuerpo()).status_code == 401
    apagado = ajustes.model_copy(update={"admin_enabled": False})
    monkeypatch.setattr("app.security.admin_access.get_settings", lambda: apagado)
    assert client.request(metodo, url, json=cuerpo()).status_code == 404


@pytest.mark.parametrize("sentencia", [
    "DELETE FROM perfiles",
    "UPDATE perfiles SET modo = 'administrador'",
    "INSERT INTO perfiles (nombre, etiqueta, motor, host, puerto, base, usuario, clave_cifrada, "
    "modo) VALUES ('x', 'x', 'postgresql', 'h', 1, 'b', 'u', 'c', 'administrador')",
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
    respuesta = web.post("/admin/connections", json=cuerpo())
    assert respuesta.status_code == 200, respuesta.text
    creada = respuesta.json()
    assert creada["name"] == "ventas-mexico"
    assert (creada["active"], creada["mcp"], creada["admin"]) == (True, False, False)
    assert creada["password_in"] == "encrypted"
    guardada = conn.execute(text("SELECT * FROM perfiles WHERE nombre = 'ventas-mexico'")).one()
    assert guardada.clave_env is None and SECRETO not in str(guardada)
    assert cifrado.descifrar(guardada.clave_cifrada).get_secret_value() == SECRETO
    # Ni la contraseña ni su versión cifrada salen de la API o llegan al log
    todo = respuesta.text + web.get("/admin/connections").text + caplog.text
    assert SECRETO not in todo and guardada.clave_cifrada not in todo
    repetida = web.post("/admin/connections", json=cuerpo(label="ventas méxico"))
    assert repetida.status_code == 422


def test_si_la_prueba_falla_no_se_guarda(web, conn, monkeypatch):
    monkeypatch.setattr(db, "probar", lambda *_: Prueba(False, "Puede escribir.", ("Borrar",)))
    respuesta = web.post("/admin/connections", json=cuerpo())
    assert respuesta.status_code == 422
    assert respuesta.json()["detail"]["message"] == "Puede escribir. Le sobra: Borrar."
    assert "ventas-mexico" not in {c.perfil.nombre for c in db.listar(conn)}


def test_editar_conserva_o_cambia_la_contrasena(web, conn, sin_conectar):
    web.post("/admin/connections", json=cuerpo())
    ruta = "/admin/connections/ventas-mexico"
    assert web.put(ruta, json=cuerpo(database="otra", password="")).json()["database"] == "otra"
    assert sin_conectar[-1][1] == SECRETO
    assert web.put(ruta, json=cuerpo(user="otro", password="nueva")).status_code == 200
    assert clave_de(db.buscar(conn, "ventas-mexico").perfil).get_secret_value() == "nueva"


@pytest.mark.parametrize("cambio", [
    {"host": "atacante.com"}, {"port": 9999}, {"user": "otro"}, {"engine": "mysql"}])
def test_la_contrasena_guardada_no_viaja_a_otro_destino(web, sin_conectar, cambio):
    web.post("/admin/connections", json=cuerpo())
    antes = len(sin_conectar)
    datos = cuerpo(password=None, **cambio)
    assert web.put("/admin/connections/ventas-mexico", json=datos).status_code == 422
    prueba = web.post("/admin/connections/test",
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
    respuesta = web.put("/admin/connections/postgresql", json=datos)
    assert respuesta.status_code == 200, respuesta.text
    assert respuesta.json()["password_in"] == "env"
    assert db.buscar(conn, "postgresql").perfil.clave_env == "POSTGRES_READONLY_PASSWORD"


def test_activar_desactivar_y_mcp(web, conn):
    ruta = "/admin/connections"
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
    respuesta = web.put("/admin/connections/mysql/active", json={"on": False})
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
    respuesta = web.post("/admin/connections", json=incompleto)
    assert respuesta.status_code == 422 and SECRETO not in respuesta.text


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
    assert not prueba.ok and prueba.sobran, prueba
    assert prueba.solucion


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
