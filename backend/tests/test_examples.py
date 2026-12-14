"""Preguntas de ejemplo por base. Los cambios en agente_app se deshacen."""

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from test_reglas import MotorDescartable

from app.agent import examples
from app.agent.examples import preguntas_de_ejemplo
from app.agent.llm import ErrorIA, LimiteIA
from app.db.reglas import get_rules_engine
from app.main import app

SEIS = [f"¿Pregunta número {n}?" for n in range(1, 7)]


@pytest.fixture
def motor(postgres, monkeypatch):
    monkeypatch.setattr(examples, "_fallos", {})
    with get_rules_engine().connect() as conn:
        # Una huella imposible: como si el esquema hubiera cambiado
        conn.execute(text("UPDATE preguntas_ejemplo SET esquema = 'x'"))
        yield MotorDescartable(conn)
        conn.rollback()


@pytest.fixture
def ia(monkeypatch):
    """IA simulada: cuenta las llamadas y guarda lo que recibió."""
    class Falsa:
        respuesta = json.dumps({"questions": SEIS})

        def __init__(self):
            self.llamadas = []

        def __call__(self, mensajes):
            self.llamadas.append(mensajes)
            if isinstance(self.respuesta, Exception):
                raise self.respuesta
            return self.respuesta

    falsa = Falsa()
    monkeypatch.setattr(examples, "completar", falsa)
    return falsa


def test_se_generan_una_vez_y_de_nuevo_si_cambia_el_esquema(motor, ia):
    assert preguntas_de_ejemplo(motor, "postgresql", "tabla a") == SEIS
    assert preguntas_de_ejemplo(motor, "postgresql", "tabla a") == SEIS
    assert len(ia.llamadas) == 1
    ia.respuesta = json.dumps({"questions": ["¿Otra?"]})
    assert preguntas_de_ejemplo(motor, "postgresql", "tabla a, tabla b") == ["¿Otra?"]
    assert len(ia.llamadas) == 2


def test_cada_base_tiene_las_suyas(motor, ia):
    preguntas_de_ejemplo(motor, "postgresql", "a")
    ia.respuesta = json.dumps({"questions": ["¿Otra?"]})
    assert preguntas_de_ejemplo(motor, "mysql", "a") == ["¿Otra?"]
    assert preguntas_de_ejemplo(motor, "postgresql", "a") == SEIS


def test_sin_repetidas_y_con_tope(motor, ia):
    ia.respuesta = "```json\n" + json.dumps({"questions": [SEIS[0], *SEIS, "¿Siete?"]}) + "\n```"
    assert preguntas_de_ejemplo(motor, "postgresql", "a") == SEIS


@pytest.mark.parametrize("fallo", [
    LimiteIA("límite"), ErrorIA("caída"), "no es json", '{"questions": []}',
])
def test_si_la_ia_falla_no_insiste_y_quedan_las_anteriores(motor, ia, fallo):
    preguntas_de_ejemplo(motor, "postgresql", "a")
    ia.respuesta = fallo
    assert preguntas_de_ejemplo(motor, "postgresql", "b") == SEIS
    assert preguntas_de_ejemplo(motor, "postgresql", "b") == SEIS
    assert len(ia.llamadas) == 2


def test_el_endpoint_manda_solo_el_esquema(motor, ia):
    app.dependency_overrides[get_rules_engine] = lambda: motor
    try:
        respuesta = TestClient(app).get("/examples?base=postgresql")
    finally:
        app.dependency_overrides.clear()
    assert respuesta.json() == {"questions": SEIS}
    enviado = str(ia.llamadas)
    assert "detalle_venta" in enviado
    assert "San José" not in enviado  # es un dato de la tabla provincias


def test_si_no_se_puede_leer_lo_guardado_no_se_gasta_ia(motor, ia):

    class Roto:
        def connect(self):
            with get_rules_engine().connect() as conn:
                conn.execute(text("SELECT * FROM no_existe"))

    app.dependency_overrides[get_rules_engine] = Roto
    try:
        respuesta = TestClient(app).get("/examples?base=postgresql")
    finally:
        app.dependency_overrides.clear()
    assert respuesta.status_code == 200
    assert respuesta.json() == {"questions": []}
    assert ia.llamadas == []
