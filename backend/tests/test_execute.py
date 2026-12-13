"""SQL editado a mano: mismos controles que el generado por la IA."""

import pytest
from fastapi.testclient import TestClient

from app.agent import sql_generator
from app.api.ask import get_auditor
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def registros(engine, monkeypatch):
    def sin_ia(_):
        raise AssertionError("/execute no debe llamar a la IA")

    monkeypatch.setattr(sql_generator, "completar", sin_ia)
    guardados = []
    app.dependency_overrides[get_auditor] = lambda: guardados.append
    yield guardados
    app.dependency_overrides.clear()


def ejecutar(sql, **extra):
    return client.post("/execute", json={"sql": sql, **extra})


def test_ejecuta_y_audita(registros):
    respuesta = ejecutar("SELECT count(*) AS n FROM provincias", question="¿Cuántas provincias?")
    assert respuesta.status_code == 200
    assert respuesta.json()["rows"] == [[7]]
    [registro] = registros
    assert registro.estado == "ejecutada"
    assert registro.pregunta == "[SQL manual] ¿Cuántas provincias?"


@pytest.mark.parametrize("sql", [
    "DELETE FROM pagos",
    "SELECT 1; DROP TABLE pagos",
    "SELECT * FROM auditoria.ejecuciones",
    "SELECT pg_sleep(60)",
])
def test_rechaza_lo_que_no_es_lectura(registros, sql):
    assert ejecutar(sql).status_code == 422
    [registro] = registros
    assert (registro.estado, registro.sql) == ("rechazada", sql)


def test_un_error_de_nombres_se_explica():
    detalle = ejecutar("SELECT nombrre FROM provincias").json()["detail"]
    assert "nombrre" in detalle["message"]


def test_un_error_que_cita_datos_no_se_muestra():
    respuesta = ejecutar("SELECT nombre::int FROM provincias")
    assert respuesta.status_code == 422
    assert "San José" not in respuesta.text


@pytest.mark.parametrize("sql", ["", "  ", "SELECT 1 -- " + "x" * 10_000])
def test_sql_vacio_o_demasiado_largo(sql):
    assert ejecutar(sql).status_code == 422
