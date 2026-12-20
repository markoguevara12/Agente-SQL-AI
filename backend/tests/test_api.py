import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

import time

from app.api.status import get_base
from app.db import disponibles
from app.db.bases import Base
from app.db.engine import get_app_engine
from app.main import app

client = TestClient(app)


def siempre(valor):
    return lambda: valor


def test_health(engine):
    respuesta = client.get("/health")
    assert respuesta.status_code == 200
    assert respuesta.json() == {"status": "ok", "database": engine.url.database}


def test_tables(engine):
    respuesta = client.get("/tables")
    assert respuesta.status_code == 200
    filas = {t["name"]: t["rows"] for t in respuesta.json()}
    assert len(filas) == 11
    assert filas["provincias"] == 7
    assert filas["ventas"] > 0


@pytest.fixture
def responden(monkeypatch):
    """Solo PostgreSQL y MySQL responden; SQL Server tarda más que la espera."""
    def responde(perfil):
        if perfil.nombre == "sqlserver":
            time.sleep(disponibles.ESPERA_SEGUNDOS + 1)
        return perfil.nombre in {"postgresql", "mysql", "sqlserver"}

    disponibles.olvidar()
    monkeypatch.setattr(disponibles, "_responde", responde)
    yield
    disponibles.olvidar()


def test_lista_solo_las_bases_que_responden(engine, responden):
    inicio = time.monotonic()
    respuesta = client.get("/databases")
    assert time.monotonic() - inicio < disponibles.ESPERA_SEGUNDOS + 0.8  # no espera a la lenta
    assert [b["name"] for b in respuesta.json()] == ["postgresql", "mysql"]
    assert [b["admin"] for b in respuesta.json()] == [True, False]
    for reservado in ("agente_lectura", "127.0.0.1", "PASSWORD"):
        assert reservado not in respuesta.text
    # La que está en uso aparece aunque no responda: el menú dice que no responde
    assert "oracle" in client.get("/databases?base=oracle").text


def test_recuerda_quien_responde_unos_segundos(engine, responden, monkeypatch):
    client.get("/databases")
    monkeypatch.setattr(disponibles, "_responde", lambda perfil: False)
    time.sleep(1.5)  # la lenta terminó en segundo plano: ahora sí aparece
    nombres = [b["name"] for b in client.get("/databases").json()]
    assert nombres == ["postgresql", "mysql", "sqlserver"]
    disponibles.olvidar()
    assert client.get("/databases").json() == []


def test_usar_una_base(engine, responden):
    respuesta = client.post("/connections/postgresql/use")
    assert respuesta.status_code == 200
    assert respuesta.json()["name"] == "postgresql"
    assert client.post("/connections/otra/use").status_code == 404
    otro_sitio = client.post("/connections/postgresql/use",
                             headers={"Origin": "https://otro.example"})
    assert otro_sitio.status_code == 403


def test_usar_una_base_que_no_responde_dice_cual(postgres):
    caida = create_engine("postgresql+psycopg://usuario_x:clave_x@127.0.0.1:1/nada",
                          connect_args={"connect_timeout": 2})
    app.dependency_overrides = {get_base: siempre(Base(postgres.perfil, caida))}
    try:
        respuesta = client.get("/health")
        assert respuesta.json()["detail"] == f"No hay conexión con la base {postgres.perfil.etiqueta}."
    finally:
        app.dependency_overrides.clear()


def test_base_desconocida(engine):
    assert client.get("/health?base=otra").status_code == 404


def test_sin_base_responde_503_sin_filtrar_detalles(postgres):
    # Puerto 1: nadie escucha ahí
    caida = create_engine(
        "postgresql+psycopg://usuario_x:clave_x@127.0.0.1:1/nada",
        connect_args={"connect_timeout": 2},
    )
    casos = [(get_base, Base(postgres.perfil, caida), ruta)
             for ruta in ("/health", "/tables", "/schema")]
    casos.append((get_app_engine, caida, "/databases"))
    try:
        for dependencia, reemplazo, ruta in casos:
            app.dependency_overrides = {dependencia: siempre(reemplazo)}
            respuesta = client.get(ruta)
            assert respuesta.status_code == 503
            assert ("base interna" in respuesta.text) == (ruta == "/databases")
            assert "usuario_x" not in respuesta.text
            assert "127.0.0.1" not in respuesta.text
    finally:
        app.dependency_overrides.clear()
