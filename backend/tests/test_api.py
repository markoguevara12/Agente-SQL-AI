from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.db.engine import get_readonly_engine
from app.main import app

client = TestClient(app)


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


def test_sin_base_responde_503_sin_filtrar_detalles():
    # Puerto 1: nadie escucha ahí
    caida = create_engine(
        "postgresql+psycopg://usuario_x:clave_x@127.0.0.1:1/nada",
        connect_args={"connect_timeout": 2},
    )
    app.dependency_overrides[get_readonly_engine] = lambda: caida
    try:
        for ruta in ("/health", "/tables"):
            respuesta = client.get(ruta)
            assert respuesta.status_code == 503
            assert "usuario_x" not in respuesta.text
            assert "127.0.0.1" not in respuesta.text
    finally:
        app.dependency_overrides.clear()
