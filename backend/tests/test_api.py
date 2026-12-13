from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app.api.status import get_base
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


def test_lista_las_bases_sin_datos_de_conexion(engine):
    respuesta = client.get("/databases")
    assert [b["name"] for b in respuesta.json()] == ["postgresql", "oracle", "mysql", "sqlserver"]
    assert [b["admin"] for b in respuesta.json()] == [True, False, False, False]
    for reservado in ("agente_lectura", "127.0.0.1", "PASSWORD"):
        assert reservado not in respuesta.text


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
            assert "usuario_x" not in respuesta.text
            assert "127.0.0.1" not in respuesta.text
    finally:
        app.dependency_overrides.clear()
