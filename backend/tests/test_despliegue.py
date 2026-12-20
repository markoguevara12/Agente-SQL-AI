"""Lo que necesita el despliegue: un ping sin bases y un arranque liviano."""

import subprocess
import sys

from fastapi.testclient import TestClient

from app.main import app


def test_el_ping_no_toca_ninguna_base(monkeypatch):
    def sin_base(*_, **__):
        raise AssertionError("El ping no debe abrir conexiones")

    monkeypatch.setattr("app.db.engine.get_app_engine", sin_base)
    monkeypatch.setattr("app.api.status.get_app_engine", sin_base)
    respuesta = TestClient(app).get("/ping")
    assert respuesta.status_code == 200 and respuesta.json() == {"status": "ok"}


def test_el_arranque_no_carga_el_driver_de_sql_server():
    """En Render no está el driver ODBC: pyodbc solo se carga al abrir una base de SQL Server."""
    codigo = "import sys, app.main; print('pyodbc' in sys.modules)"
    salida = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True,
                            check=True)
    assert salida.stdout.strip() == "False"
