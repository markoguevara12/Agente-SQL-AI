import json

import pytest
from fastapi.testclient import TestClient

from app.agent import explainer
from app.agent.llm import LimiteIA
from app.db.relations import listar_relaciones
from app.db.schema import Columna, LlaveForanea, Tabla
from app.main import app

client = TestClient(app)
VALIDA = json.dumps({"description": "Guarda ventas.", "questions": ["¿Una?", "¿Dos?", "¿Tres?"]})


def tabla(nombre, columnas, pk=("id",), foraneas=()):
    return Tabla(nombre, None, tuple(Columna(n, t, None) for n, t in columnas), pk, foraneas, ())


def pares(*tablas):
    return [(r.tabla, *r.columnas, r.tabla_destino, r.deducida) for r in listar_relaciones(tablas)]


CLIENTES = tabla("clientes", [("id", "INTEGER")])


@pytest.mark.parametrize("columna", ["cliente_id", "id_cliente", "CLIENTE_ID"])
def test_deduce_por_nombre(columna):
    ventas = tabla("ventas", [("id", "BIGINT"), (columna, "BIGINT")])
    assert pares(CLIENTES, ventas) == [("ventas", columna, "clientes", True)]


def test_deduce_plurales_en_es():
    sucursales = tabla("sucursales", [("id", "INTEGER")])
    ventas = tabla("ventas", [("sucursal_id", "INTEGER")])
    assert pares(sucursales, ventas) == [("ventas", "sucursal_id", "sucursales", True)]


def test_la_declarada_no_se_repite_como_deducida():
    llave = LlaveForanea(("cliente_id",), "clientes", ("id",))
    ventas = tabla("ventas", [("cliente_id", "INTEGER")], foraneas=(llave,))
    assert pares(CLIENTES, ventas) == [("ventas", "cliente_id", "clientes", False)]


@pytest.mark.parametrize("tablas", [
    (CLIENTES, tabla("ventas", [("cliente_id", "VARCHAR(20)")])),  # otro tipo
    (CLIENTES, tabla("ventas", [("factura_id", "INTEGER")])),  # no hay tabla
    (tabla("clientes", [("cliente_id", "INTEGER")], pk=("cliente_id",)),),  # su propia llave
    (tabla("clientes", [("a", "INTEGER"), ("b", "INTEGER")], pk=("a", "b")),  # llave compuesta
     tabla("ventas", [("cliente_id", "INTEGER")])),
])
def test_no_deduce_de_mas(tablas):
    assert pares(*tablas) == []


def test_esquema_real(engine):
    cuerpo = client.get("/schema").json()
    assert len(cuerpo["tables"]) == 11
    assert len(cuerpo["relations"]) == 14
    assert not any(r["inferred"] for r in cuerpo["relations"])
    inventario = next(t for t in cuerpo["tables"] if t["name"] == "inventario")
    assert [c["name"] for c in inventario["columns"] if c["primary_key"]] == [
        "producto_id", "sucursal_id"]


@pytest.fixture
def modelo(monkeypatch, engine):
    recibidos = []
    explainer._guardadas.clear()

    def preparar(*respuestas):
        pendientes = list(respuestas)

        def completar(mensajes):
            recibidos.append(mensajes)
            resultado = pendientes.pop(0)
            if isinstance(resultado, Exception):
                raise resultado
            return resultado

        monkeypatch.setattr(explainer, "completar", completar)
        return recibidos

    yield preparar
    explainer._guardadas.clear()


def test_explica_una_sola_vez_y_sin_datos(modelo):
    recibidos = modelo(f"```json\n{VALIDA}\n```")
    for _ in range(2):
        respuesta = client.post("/tables/ventas/explain")
        assert respuesta.status_code == 200
        assert respuesta.json() == json.loads(VALIDA)
    assert len(recibidos) == 1
    assert "Guanacaste" not in str(recibidos)


@pytest.mark.parametrize(("respuesta", "codigo"), [
    ("no es json", 502),
    ('{"description": "x", "questions": []}', 502),
    (LimiteIA("Esperá."), 429),
])
def test_los_fallos_no_se_guardan(modelo, respuesta, codigo):
    modelo(respuesta, VALIDA)
    fallo = client.post("/tables/ventas/explain")
    assert fallo.status_code == codigo
    assert fallo.json()["detail"]["message"]
    assert client.post("/tables/ventas/explain").status_code == 200


def test_tabla_inexistente_no_llama_a_la_ia(modelo):
    recibidos = modelo()
    assert client.post("/tables/pg_user/explain").status_code == 404
    assert recibidos == []


class SinPermiso(Exception):
    sqlstate = "42501"


def test_lee_columnas_sin_permiso_sobre_pg_collation(postgres, monkeypatch):
    """Bases públicas como RNAcentral no dejan leer pg_collation, que SQLAlchemy consulta."""
    from sqlalchemy.engine.reflection import Inspector
    from sqlalchemy.exc import DBAPIError

    from app.db.bases import Base, explicar_fallo
    from app.db.schema import leer_esquema

    normal = leer_esquema.__wrapped__(postgres)

    def denegado(*args, **kwargs):
        raise DBAPIError("SELECT ... pg_collation", None, SinPermiso("permission denied"))

    monkeypatch.setattr(Inspector, "get_multi_columns", denegado)
    sin_permiso = leer_esquema.__wrapped__(Base(postgres.perfil, postgres.engine))
    assert [t.nombre for t in sin_permiso] == [t.nombre for t in normal]
    for antes, ahora in zip(normal, sin_permiso, strict=True):
        assert [c.nombre for c in ahora.columnas] == [c.nombre for c in antes.columnas]
        assert ahora.llave_primaria == antes.llave_primaria
        assert ahora.foraneas == antes.foraneas
    error = DBAPIError("x", None, SinPermiso("permission denied"))
    assert explicar_fallo(error, "RNAcentral") == (
        "El usuario de la base RNAcentral no tiene permiso para esa lectura.")
