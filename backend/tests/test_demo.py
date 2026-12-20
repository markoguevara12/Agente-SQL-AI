"""Demo pública: administrador que revierte, tope de la IA, preguntas guardadas y bases fijas."""

import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_llm import respuesta
from test_reglas import MotorDescartable

from app.agent import admin as flujo
from app.agent import llm, sql_generator
from app.agent.examples import guardar_consultas
from app.agent.llm import LimiteIA
from app.agent.sql_generator import ParteSQL
from app.api.admin import get_admin_auditor
from app.api.ask import get_auditor
from app.config import RAIZ, Settings, get_settings
from app.db.engine import get_admin_engine, get_app_engine
from app.db.reglas import get_rules_engine
from app.db.schema import leer_esquema
from app.main import app
from app import preparar_demo
from app.preparar_demo import leer_preguntas

SECRETO = "secreto-de-prueba"
SAL = "sal-de-prueba-bastante-larga"
PARTES = "Provincias y sucursales"
TABLA = "prueba_demo"
client = TestClient(app)  # sin clave de administrador


def de(ip: str, secreto: str = SECRETO) -> dict[str, str]:
    """Encabezados que manda Next con la IP del visitante."""
    return {"X-Client-IP": ip, "X-Demo-Proxy": secreto}


@pytest.fixture
def demo(monkeypatch):
    variables = {"DEMO_MODE": "true", "ADMIN_ENABLED": "true", "DEMO_PROXY_SECRET": SECRETO,
                 "DEMO_BASES": "postgresql,rnacentral", "DEMO_PREGUNTAS_POR_HORA": "2",
                 "DEMO_PREGUNTAS_POR_DIA": "3", "DEMO_LLAMADAS_POR_DIA": "4",
                 "DEMO_IP_SALT": SAL}
    for nombre, valor in variables.items():
        monkeypatch.setenv(nombre, valor)
    monkeypatch.delenv("ADMIN_KEY", raising=False)
    get_settings.cache_clear()
    with get_app_engine().begin() as conn:
        conn.execute(text("DELETE FROM uso_ia"))
    yield get_settings()
    with get_app_engine().begin() as conn:
        conn.execute(text("DELETE FROM uso_ia"))
    get_settings.cache_clear()


@pytest.fixture
def registros():
    guardados = []
    app.dependency_overrides[get_auditor] = lambda: guardados.append
    app.dependency_overrides[get_admin_auditor] = lambda: guardados.append
    yield guardados
    app.dependency_overrides.pop(get_auditor)
    app.dependency_overrides.pop(get_admin_auditor)


@pytest.fixture
def tabla(postgres, demo, registros, monkeypatch):
    admin = get_admin_engine(postgres.perfil)
    with admin.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {TABLA}"))
        conn.execute(text(f"CREATE TABLE {TABLA} (id int PRIMARY KEY, n int)"))
        conn.execute(text(f"INSERT INTO {TABLA} VALUES (1, 1), (2, 2), (3, 3)"))
    leer_esquema.cache_clear()
    flujo._pendientes.clear()
    monkeypatch.setattr(flujo, "completar", lambda mensajes: "Explicación.")
    yield admin
    with admin.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {TABLA}"))
    leer_esquema.cache_clear()


_visitas = iter(range(1, 255))


def proponer(sql):
    """Cada propuesta, de otro visitante: el tope por pregunta se prueba aparte."""
    respuesta = client.post("/admin/proposals", json={"request": "pedido", "sql": sql},
                            headers=de(f"198.51.100.{next(_visitas)}"))
    assert respuesta.status_code == 200, respuesta.json()
    return respuesta


def aprobar(propuesta, confirmacion=""):
    return client.post(f"/admin/proposals/{propuesta['id']}/approve",
                       json={"approved_by": "visita", "confirmation": confirmacion})


def valores(admin):
    with admin.connect() as conn:
        return list(conn.execute(text(f"SELECT n FROM {TABLA} ORDER BY id")).scalars())


# --- Modo administrador: abierto y siempre revertido ---

def test_la_demo_arranca_con_administrador_sin_clave():
    datos = get_settings().model_dump() | {"admin_enabled": True, "admin_key": None,
                                           "demo_mode": True, "demo_ip_salt": SAL}
    assert Settings(_env_file=None, **datos).admin_enabled


@pytest.mark.parametrize("sal", [None, "corta"])
def test_la_demo_no_arranca_sin_sal(sal):
    datos = get_settings().model_dump() | {"demo_mode": True, "demo_ip_salt": sal}
    with pytest.raises(ValueError, match="DEMO_IP_SALT"):
        Settings(_env_file=None, **datos)


def test_el_hash_depende_de_la_sal(demo, monkeypatch):
    antes = _hash("203.0.113.1")
    monkeypatch.setenv("DEMO_IP_SALT", "otra-sal-tambien-bastante-larga")
    get_settings.cache_clear()
    assert _hash("203.0.113.1") != antes
    import hashlib
    assert _hash("203.0.113.1") != hashlib.sha256(b"203.0.113.1").hexdigest()


def test_se_entra_sin_clave(demo):
    assert client.get("/admin/status").json() == {"enabled": True, "demo": True}
    assert client.post("/admin/session").status_code == 200


def test_lo_aprobado_se_ejecuta_y_se_revierte(tabla, registros):
    p = proponer(f"UPDATE {TABLA} SET n = n + 10 WHERE id = 1").json()
    cuerpo = aprobar(p).json()
    assert (cuerpo["affected_rows"], cuerpo["reverted"]) == (1, True)
    assert valores(tabla) == [1, 2, 3]
    assert [r.estado for r in registros] == ["propuesta", "aprobada", "revertida"]


def test_borrar_todo_y_la_estructura_tambien_se_revierten(tabla):
    p = proponer(f"DELETE FROM {TABLA}").json()
    assert aprobar(p, p["confirmation"]).json()["affected_rows"] == 3
    p = proponer(f"ALTER TABLE {TABLA} ADD COLUMN extra int").json()
    assert aprobar(p, p["confirmation"] or "").json()["reverted"]
    p = proponer(f"DROP TABLE {TABLA}").json()
    assert aprobar(p, p["confirmation"]).status_code == 200
    assert valores(tabla) == [1, 2, 3]
    with tabla.connect() as conn:
        columnas = conn.execute(text(
            "SELECT count(*) FROM information_schema.columns WHERE table_name = :t"),
            {"t": TABLA}).scalar_one()
    assert columnas == 2


def test_lo_que_no_se_revierte_queda_como_propuesta(tabla, registros):
    p = proponer(f"VACUUM ANALYZE {TABLA}").json()
    assert p["can_run"] is False
    respuesta = aprobar(p)
    assert respuesta.status_code == 422
    assert "no se puede revertir" in respuesta.json()["detail"]["message"]
    assert registros[-1].estado == "error"


def test_una_tabla_bloqueada_no_deja_esperando(tabla, postgres):
    """lock_timeout corta la espera y la transacción no deja bloqueos abiertos."""
    p = proponer(f"UPDATE {TABLA} SET n = 0 WHERE id = 1").json()
    with tabla.connect() as otra:
        otra.execute(text(f"LOCK TABLE {TABLA} IN ACCESS EXCLUSIVE MODE"))
        inicio = time.perf_counter()
        respuesta = aprobar(p)
        espera = time.perf_counter() - inicio
        otra.rollback()
    assert respuesta.status_code == 422
    assert "bloqueada" in respuesta.json()["detail"]["message"]
    assert espera < get_settings().demo_admin_timeout_seconds
    with tabla.connect() as conn:
        abiertas = conn.execute(text(
            "SELECT count(*) FROM pg_locks l JOIN pg_class c ON c.oid = l.relation "
            "WHERE c.relname = :t"), {"t": TABLA}).scalar_one()
    assert abiertas == 0
    assert valores(tabla) == [1, 2, 3]


def test_una_sentencia_larga_se_corta(tabla, monkeypatch):
    monkeypatch.setenv("DEMO_ADMIN_TIMEOUT_SECONDS", "1")
    get_settings.cache_clear()
    # Contar las filas es inmediato; calcular el valor nuevo, no
    p = proponer(f"UPDATE {TABLA} SET n = (SELECT count(*) FROM generate_series(1, 300000000)) "
                 "WHERE id = 1").json()
    respuesta = aprobar(p)
    assert respuesta.status_code == 422
    assert "tiempo máximo" in respuesta.json()["detail"]["message"]
    assert valores(tabla) == [1, 2, 3]


# --- Tope de la IA ---

@pytest.fixture
def ia(monkeypatch, demo, registros):
    llamadas = []

    def completar(mensajes):
        llamadas.append(mensajes)
        return "```sql\nSELECT count(*) AS provincias FROM provincias;\n```"

    monkeypatch.setattr(sql_generator, "completar", completar)
    return llamadas


def preguntar(ip, secreto=SECRETO, texto="¿Cuántas provincias hay?"):
    return client.post("/ask", json={"question": texto}, headers=de(ip, secreto))


def test_tope_por_hora_por_visitante(ia):
    assert [preguntar("203.0.113.5").status_code for _ in range(2)] == [200, 200]
    tope = preguntar("203.0.113.5")
    assert tope.status_code == 429
    mensaje = tope.json()["detail"]["message"]
    assert "2 preguntas por hora" in mensaje and "preguntas de ejemplo" in mensaje
    assert len(ia) == 2  # la tercera no llegó a la IA
    assert preguntar("203.0.113.6").status_code == 200  # otro visitante sí puede


def test_tope_por_dia(ia):
    with get_app_engine().begin() as conn:
        # Dos de hace tres horas: no cuentan para la hora, sí para el día
        conn.execute(text(
            "INSERT INTO uso_ia (tipo, visitante, momento) SELECT 'pregunta', visitante, "
            "now() - interval '3 hours' FROM (VALUES (:v), (:v)) AS x(visitante)"),
            {"v": _hash("203.0.113.7")})
    assert preguntar("203.0.113.7").status_code == 200
    tope = preguntar("203.0.113.7")
    assert tope.status_code == 429
    assert "3 preguntas por día" in tope.json()["detail"]["message"]


def _hash(ip):
    from starlette.requests import Request

    from app.security.cuota import visitante
    return visitante(Request({"type": "http", "headers": [], "client": None}), ip, SECRETO)


def test_sin_el_secreto_no_se_cree_la_ip(ia):
    """Sin la firma de Next, cada IP inventada cuenta como el mismo visitante."""
    codigos = [preguntar(f"192.0.2.{n}", secreto="otro").status_code for n in range(3)]
    assert codigos == [200, 200, 429]
    with get_app_engine().connect() as conn:
        guardados = conn.execute(text("SELECT visitante FROM uso_ia")).scalars().all()
    assert "192.0.2" not in "".join(guardados)  # se guarda el hash, no la IP


def test_tope_global_de_llamadas(demo, monkeypatch):
    monkeypatch.setattr(llm.litellm, "completion", lambda **_: respuesta("SELECT 1"))
    for _ in range(4):
        assert llm.completar([]) == "SELECT 1"
    with pytest.raises(LimiteIA, match="límite de uso de la IA por hoy"):
        llm.completar([])


def test_fuera_de_la_demo_no_hay_tope(monkeypatch, registros):
    monkeypatch.setattr(sql_generator, "completar",
                        lambda m: "```sql\nSELECT count(*) AS n FROM provincias;\n```")
    with get_app_engine().connect() as conn:
        antes = conn.execute(text("SELECT count(*) FROM uso_ia")).scalar_one()
    for _ in range(3):
        assert preguntar("203.0.113.9").status_code == 200
    with get_app_engine().connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM uso_ia")).scalar_one() == antes


# --- Preguntas de ejemplo con su SQL guardado ---

@pytest.fixture
def guardadas(postgres):
    with get_rules_engine().connect() as conn:
        motor = MotorDescartable(conn)
        guardar_consultas(motor, "postgresql", ["¿Cuántas provincias hay?", "¿Y clientes?",
                                                PARTES], "x", [
            [ParteSQL(None, "SELECT count(*) AS provincias FROM provincias")], None,
            [ParteSQL("Provincias", "SELECT count(*) AS n FROM provincias"),
             ParteSQL("Sucursales", "SELECT count(*) AS n FROM sucursales")]])
        app.dependency_overrides[get_rules_engine] = lambda: motor
        yield motor
        app.dependency_overrides.pop(get_rules_engine)
        conn.rollback()


def test_una_pregunta_de_ejemplo_no_usa_la_ia(demo, guardadas, registros, monkeypatch):
    def sin_ia(mensajes):
        raise AssertionError("No debía llamar a la IA")

    monkeypatch.setattr(sql_generator, "completar", sin_ia)
    for _ in range(4):  # más que el tope: no cuentan
        cuerpo = preguntar("203.0.113.10", texto=" ¿Cuántas  provincias hay? ").json()
        assert cuerpo["rows"] == [[7]]
    assert registros[-1].estado == "ejecutada"  # pasó por security/ y quedó auditada
    assert registros[-1].pregunta == "¿Cuántas  provincias hay?"


def test_sin_sql_guardado_usa_la_ia(ia, guardadas):
    assert preguntar("203.0.113.11", texto="¿Y clientes?").status_code == 200
    assert len(ia) == 1


def test_una_pregunta_de_varias_partes_tampoco_usa_la_ia(demo, guardadas, registros,
                                                        monkeypatch):
    monkeypatch.setattr(sql_generator, "completar", _sin_ia)
    cuerpo = preguntar("203.0.113.13", texto=PARTES).json()
    assert [p["title"] for p in cuerpo["parts"]] == ["Provincias", "Sucursales"]
    assert cuerpo["parts"][0]["result"]["rows"] == [[7]]
    assert [r.estado for r in registros[-2:]] == ["ejecutada", "ejecutada"]


def test_una_parte_guardada_que_falla_no_llama_a_la_ia(demo, guardadas, monkeypatch):
    monkeypatch.setattr(sql_generator, "completar", _sin_ia)
    guardar_consultas(guardadas, "postgresql", ["¿Cuántas provincias hay?", "¿Y clientes?",
                                                PARTES], "x", [None, None, [
        ParteSQL("Bien", "SELECT count(*) AS n FROM provincias"),
        ParteSQL("Mal", "SELECT columna_que_no_existe FROM provincias")]])
    partes = preguntar("203.0.113.14", texto=PARTES).json()["parts"]
    assert partes[0]["error"] is None and partes[1]["error"]


def _sin_ia(mensajes):
    raise AssertionError("No debía llamar a la IA")


def test_un_sql_guardado_peligroso_no_se_ejecuta(demo, guardadas, registros):
    guardar_consultas(guardadas, "postgresql", ["¿Cuántas provincias hay?"], "x",
                      [[ParteSQL(None, "DROP TABLE provincias")]])
    respuesta = preguntar("203.0.113.12")
    assert respuesta.status_code == 422  # security/ lo frena aunque venga de agente_app
    assert registros[-1].estado == "rechazada"


# --- Bases fijas y lo que solo se mira ---

def test_las_bases_de_la_demo_se_ven_aunque_tarden(demo, monkeypatch):
    def nunca(*_, **__):
        raise AssertionError("En la demo no se prueba si responden")

    monkeypatch.setattr("app.api.status.disponibles.responden", nunca)
    nombres = [b["name"] for b in client.get("/databases").json()]
    assert nombres[0] == "postgresql" and set(nombres) <= {"postgresql", "rnacentral"}


def test_solo_las_bases_de_la_demo(demo, monkeypatch):
    monkeypatch.setenv("DEMO_BASES", "postgresql")
    get_settings.cache_clear()
    assert [b["name"] for b in client.get("/databases").json()] == ["postgresql"]
    assert client.post("/connections/oracle/use").status_code == 404
    assert client.post("/ask?base=oracle", json={"question": "x"}).status_code == 404


def test_la_demo_no_usa_el_usuario_de_conexiones(demo, monkeypatch):
    def prohibido():
        raise AssertionError("la demo no usa el usuario de conexiones")
    monkeypatch.setattr("app.db.conexiones.get_connections_engine", prohibido)
    respuesta = client.get("/connections")
    assert respuesta.status_code == 403 and "versión local" in respuesta.text
    # Cambiar de base sí: usa los perfiles de la base propia
    assert client.post("/connections/postgresql/use").status_code == 200


def test_las_reglas_no_se_guardan(demo):
    respuesta = client.post("/rules", json={"type": "sinonimo", "value": "x"})
    assert respuesta.status_code == 403
    assert client.delete("/groups/1").status_code == 403


def test_el_archivo_de_preguntas_de_rnacentral_es_valido():
    preguntas = leer_preguntas(RAIZ / "database" / "demo" / "rnacentral.txt")
    assert 4 <= len(preguntas) <= 6
    assert any("pseudogenes" in p.lower() and "," in p for p in preguntas)  # la de varias partes


def test_el_archivo_de_preguntas_de_pura_vida_es_valido():
    preguntas = leer_preguntas(RAIZ / "database" / "demo" / "pura_vida.txt")
    assert 4 <= len(preguntas) <= 6
    assert any("por mes" in p for p in preguntas)
    assert not any("50000" in p for p in preguntas)  # devolvía cero filas


def test_preparar_reusa_el_sql_guardado_sin_ia(monkeypatch, postgres):
    def no_llamar(*args, **kwargs):
        raise AssertionError("con SQL guardado no se llama a la IA")
    monkeypatch.setattr(preparar_demo, "generar_partes", no_llamar)
    guardadas = [ParteSQL(titulo=None, sql="SELECT nombre FROM provincias")]
    partes = preparar_demo._probar("¿Provincias?", postgres, lambda *a, **k: None, None, guardadas)
    assert partes == guardadas

