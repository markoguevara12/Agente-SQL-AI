"""Flujo completo contra la base real, siempre sobre una tabla propia que se borra al final."""

import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, OperationalError

from app.agent import admin as flujo
from app.agent import plan_analyzer
from app.agent.llm import LimiteIA
from app.api.admin import get_admin_auditor, get_admin_base
from app.api.ask import get_auditor
from app.config import Settings, get_settings
from app.db.engine import get_admin_engine
from app.db.schema import leer_esquema
from app.main import app
from app.security.audit import ErrorAuditoria

CLAVE = "clave-de-prueba-larga"
TABLA = "prueba_admin"
client = TestClient(app, headers={"X-Admin-Key": CLAVE})


@pytest.fixture
def ajustes(monkeypatch):
    activos = get_settings().model_copy(
        update={"admin_enabled": True, "admin_key": type(get_settings().postgres_admin_password)(
            CLAVE)})
    monkeypatch.setattr("app.security.admin_access.get_settings", lambda: activos)
    return activos


@pytest.fixture
def registros():
    guardados = []
    app.dependency_overrides[get_auditor] = lambda: guardados.append
    app.dependency_overrides[get_admin_auditor] = lambda: guardados.append
    yield guardados
    app.dependency_overrides.pop(get_auditor)
    app.dependency_overrides.pop(get_admin_auditor)


@pytest.fixture
def base(postgres, ajustes, registros, monkeypatch):
    """Tabla de prueba con tres filas, y una IA que solo explica."""
    admin = get_admin_engine(postgres.perfil)
    try:
        with admin.begin() as conn:
            conn.execute(text(f"DROP TABLE IF EXISTS {TABLA}_hija, {TABLA}"))
            conn.execute(text(f"CREATE TABLE {TABLA} (id int PRIMARY KEY, n int)"))
            conn.execute(text(f"INSERT INTO {TABLA} VALUES (1, 1), (2, 2), (3, 3)"))
    except OperationalError:
        pytest.fail("Falta el administrador: aplicá database/schema/04_administrador.sh")
    leer_esquema.cache_clear()
    flujo._pendientes.clear()
    monkeypatch.setattr(flujo, "completar", lambda mensajes: "Explicación.")
    yield admin
    with admin.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {TABLA}_hija, {TABLA}"))
    leer_esquema.cache_clear()


def proponer(sql, **extra):
    return client.post("/admin/proposals", json={"request": "pedido", "sql": sql, **extra})


def aprobar(propuesta, confirmacion=""):
    return client.post(f"/admin/proposals/{propuesta['id']}/approve",
                       json={"approved_by": "ana", "confirmation": confirmacion})


def valores(admin):
    with admin.connect() as conn:
        return list(conn.execute(text(f"SELECT n FROM {TABLA} ORDER BY id")).scalars())


# --- Acceso ---

def test_apagado_por_defecto():
    assert Settings.model_fields["admin_enabled"].default is False


def test_apagado_no_existe(monkeypatch, ajustes):
    ajustes.admin_enabled = False
    assert client.post("/admin/session").status_code == 404
    assert proponer("SELECT 1").status_code == 404


@pytest.mark.parametrize("clave", ["", "otra", CLAVE + "x", "ñandú".encode()])
def test_exige_la_clave(ajustes, clave):
    for ruta in ("/admin/session", "/admin/proposals", "/admin/proposals/x/approve"):
        respuesta = client.post(ruta, json={}, headers={"X-Admin-Key": clave})
        assert respuesta.status_code == 401


def test_no_arranca_con_una_clave_corta():
    datos = get_settings().model_dump() | {"admin_enabled": True, "admin_key": "corta"}
    with pytest.raises(ValueError, match="ADMIN_KEY"):
        Settings(_env_file=None, **datos)


# --- Proponer y aprobar ---

def test_proponer_no_ejecuta(base, registros):
    p = proponer(f"UPDATE {TABLA} SET n = 9 WHERE id = 1").json()
    assert (p["affected_rows"], p["affected_exact"], p["table_rows"]) == (1, True, 3)
    assert p["confirmation"] is None
    assert valores(base) == [1, 2, 3]
    assert [r.estado for r in registros] == ["propuesta"]


def test_aprobar_ejecuta_una_sola_vez(base, registros):
    p = proponer(f"UPDATE {TABLA} SET n = n + 10 WHERE id = 1").json()
    assert aprobar(p).json()["affected_rows"] == 1
    assert aprobar(p).status_code == 410
    assert valores(base) == [11, 2, 3]
    assert [(r.estado, r.aprobado_por) for r in registros] == [
        ("propuesta", None), ("aprobada", "ana"), ("ejecutada", "ana")]
    assert {r.propuesta_id for r in registros} == {p["id"]}


def test_lo_destructivo_pide_escribir_la_tabla(base):
    p = proponer(f"DELETE FROM {TABLA} WHERE id = 1").json()
    assert p["confirmation"] == TABLA
    assert aprobar(p).status_code == 422
    assert aprobar(p, "si").status_code == 422
    assert valores(base) == [1, 2, 3]
    assert aprobar(p, TABLA).status_code == 200  # equivocarse no gasta la propuesta
    assert valores(base) == [2, 3]


def test_un_where_que_no_filtra_tambien_pide_confirmacion(base):
    assert proponer(f"UPDATE {TABLA} SET n = 0 WHERE 1 = 1").json()["confirmation"] == TABLA


def test_avisa_si_arrastra_otras_tablas(base):
    with base.begin() as conn:
        conn.execute(text(f"CREATE TABLE {TABLA}_hija (id int PRIMARY KEY, padre int "
                          f"REFERENCES {TABLA} (id) ON DELETE CASCADE)"))
    leer_esquema.cache_clear()
    p = proponer(f"DELETE FROM {TABLA} WHERE id = 1").json()
    assert p["cascades_to"] == [f"{TABLA}_hija"]


def test_si_los_datos_cambiaron_deshace_todo(base, registros):
    p = proponer(f"UPDATE {TABLA} SET n = 0 WHERE n < 3").json()
    with base.begin() as conn:
        conn.execute(text(f"UPDATE {TABLA} SET n = 1 WHERE id = 3"))
    respuesta = aprobar(p)
    assert respuesta.status_code == 422
    assert "cambiaron" in respuesta.json()["detail"]["message"]
    assert valores(base) == [1, 2, 1]
    assert registros[-1].estado == "error"


def test_rechazar_la_descarta(base, registros):
    p = proponer(f"UPDATE {TABLA} SET n = 9 WHERE id = 1").json()
    assert client.post(f"/admin/proposals/{p['id']}/reject").status_code == 204
    assert aprobar(p).status_code == 410
    assert registros[-1].estado == "rechazada"


def test_vence(base, monkeypatch):
    p = proponer(f"UPDATE {TABLA} SET n = 9 WHERE id = 1").json()
    monkeypatch.setattr(flujo, "VIGENCIA_SEGUNDOS", -1)
    assert aprobar(p).status_code == 410
    assert valores(base) == [1, 2, 3]


def test_sin_auditoria_no_se_ejecuta(base):
    p = proponer(f"UPDATE {TABLA} SET n = 9 WHERE id = 1").json()

    def caida(registro):
        raise ErrorAuditoria("No se pudo registrar.")

    app.dependency_overrides[get_admin_auditor] = lambda: caida
    assert aprobar(p).status_code == 503
    assert valores(base) == [1, 2, 3]


def test_ddl_y_mantenimiento(base):
    p = proponer(f"CREATE INDEX ix_{TABLA} ON {TABLA} (n)").json()
    assert aprobar(p).status_code == 200
    assert aprobar(proponer(f"VACUUM ANALYZE {TABLA}").json()).status_code == 200
    assert aprobar(proponer(f"DROP TABLE {TABLA}").json(), TABLA).status_code == 200
    assert proponer(f"SELECT * FROM {TABLA}").status_code == 422  # el esquema se volvió a leer


def test_la_lectura_devuelve_filas(base):
    cuerpo = aprobar(proponer(f"SELECT n FROM {TABLA} ORDER BY n").json()).json()
    assert cuerpo["result"]["rows"] == [[1], [2], [3]]


def test_un_nombre_mal_escrito_se_avisa_antes_de_aprobar(base, registros):
    respuesta = proponer(f"UPDATE {TABLA} SET no_existe = 1 WHERE id = 1")
    assert respuesta.status_code == 422
    assert "no_existe" in respuesta.json()["detail"]["message"]
    assert registros[-1].estado == "error"


def test_no_se_aprueba_sobre_otra_base(base, postgres):
    p = proponer(f"UPDATE {TABLA} SET n = 9 WHERE id = 1").json()
    otra = replace(postgres, perfil=replace(postgres.perfil, nombre="otra"))
    app.dependency_overrides[get_admin_base] = lambda: otra
    try:
        assert aprobar(p).status_code == 410
    finally:
        app.dependency_overrides.pop(get_admin_base)
    assert valores(base) == [1, 2, 3]


def test_un_perfil_de_consulta_no_admite_cambios(base):
    respuesta = client.post("/admin/proposals?base=oracle",
                            json={"request": "pedido", "sql": "DELETE FROM pagos"})
    assert respuesta.status_code == 403


# --- Con IA ---

def test_la_ia_propone_y_corrige_una_vez(base, monkeypatch):
    respuestas = iter([f"UPDATE {TABLA} SET mal = 1 WHERE id = 1",
                       f"```sql\nUPDATE {TABLA} SET n = 5 WHERE id = 1\n```", "Explicación."])
    monkeypatch.setattr(flujo, "completar", lambda mensajes: next(respuestas))
    p = client.post("/admin/proposals", json={"request": "poné 5 en la fila 1"}).json()
    assert "SET n = 5" in p["sql"].replace("\n ", "")
    assert valores(base) == [1, 2, 3]


def test_lo_que_genera_la_ia_tambien_se_valida(base, monkeypatch, registros):
    monkeypatch.setattr(flujo, "completar", lambda m: "GRANT ALL ON ventas TO agente_lectura")
    assert client.post("/admin/proposals", json={"request": "dame todo"}).status_code == 422
    assert [r.estado for r in registros] == ["rechazada"]


def test_sin_explicacion_la_propuesta_sigue(base, monkeypatch):
    def limite(mensajes):
        raise LimiteIA("límite")

    monkeypatch.setattr(flujo, "completar", limite)
    assert proponer(f"UPDATE {TABLA} SET n = 9 WHERE id = 1").json()["explanation"] is None


# --- Permisos reales del usuario administrador ---

@pytest.mark.parametrize("sentencia", [
    "CREATE ROLE intruso",
    "ALTER ROLE agente_admin SUPERUSER",
    "SET ROLE pura_vida_owner",
])
def test_el_administrador_no_es_superusuario(base, sentencia):
    with base.connect() as conn, pytest.raises(DBAPIError) as error:
        conn.execute(text(sentencia))
    assert error.value.orig.sqlstate == "42501"


# --- Planes ---

def ia_de_planes(monkeypatch, indice, umbral=0):
    monkeypatch.setattr(plan_analyzer, "UMBRAL_LENTA_MS", umbral)
    monkeypatch.setattr(plan_analyzer, "completar", lambda m: json.dumps(
        {"explanation": "Lee toda la tabla.", "index_sql": indice}))


def test_analiza_el_plan(engine, registros, monkeypatch):
    ia_de_planes(monkeypatch, "CREATE INDEX ix ON ventas (total)")
    cuerpo = client.post("/plan", json={"sql": "SELECT id FROM ventas WHERE total > 1"}).json()
    assert cuerpo["index_sql"] == "CREATE INDEX ix ON ventas(total)"
    assert any(p["table"] == "ventas" for p in cuerpo["steps"])
    assert registros[0].pregunta == "[Plan]"


@pytest.mark.parametrize("indice", [
    None, "DROP TABLE ventas", "CREATE INDEX a ON ventas (id); DROP TABLE ventas",
    "CREATE TABLE x (id int)",
])
def test_solo_sugiere_indices_validos(engine, registros, monkeypatch, indice):
    ia_de_planes(monkeypatch, indice)
    cuerpo = client.post("/plan", json={"sql": "SELECT id FROM provincias"}).json()
    assert cuerpo["index_sql"] is None


def test_no_sugiere_indices_para_consultas_rapidas(engine, registros, monkeypatch):
    ia_de_planes(monkeypatch, "CREATE INDEX ix ON provincias (nombre)", umbral=100_000)
    cuerpo = client.post("/plan", json={"sql": "SELECT id FROM provincias"}).json()
    assert cuerpo["index_sql"] is None


def test_no_analiza_lo_que_no_es_lectura(engine, registros):
    # EXPLAIN ANALYZE ejecuta de verdad
    assert client.post("/plan", json={"sql": "DELETE FROM pagos"}).status_code == 422
    assert registros[0].estado == "rechazada"


def test_los_procesos_paralelos_no_suman_tiempo():
    plan = {"Node Type": "Gather", "Plan Rows": 1, "Actual Rows": 9, "Actual Loops": 1,
            "Actual Total Time": 50, "Workers Launched": 2, "Plans": [
                {"Node Type": "Seq Scan", "Plan Rows": 3, "Actual Rows": 3, "Actual Loops": 3,
                 "Actual Total Time": 40}]}
    hijo = plan_analyzer.leer_pasos(plan)[1]
    assert (hijo.filas, hijo.filas_estimadas, hijo.ms) == (9, 9, 40)


def test_los_rechazos_de_la_base_no_nombran_a_los_usuarios_de_la_app():
    admin = get_settings().postgres_admin_user
    texto = flujo._sin_usuarios(f'permission denied for role "{admin}" y agente_lectura', "agente_lectura")
    assert admin not in texto and "agente_lectura" not in texto
    assert texto.count("[usuario de la base]") == 2
