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


def test_con_secreto_privado_solo_atiende_a_quien_lo_manda(monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("PRIVATE_PROXY_SECRET", "secreto-de-prueba-bastante-largo")
    get_settings.cache_clear()
    try:
        cliente = TestClient(app)
        # El chequeo de salud de Render no lo manda
        assert cliente.get("/ping").status_code == 200
        for encabezados in ({}, {"X-Private-Proxy": "otro"}, {"X-Private-Proxy": ""}):
            respuesta = cliente.get("/databases", headers=encabezados)
            assert respuesta.status_code == 403
            assert respuesta.json() == {"detail": "No autorizado."}
        # Con el secreto pasa: lo que responda después ya no es el 403 del filtro
        respuesta = cliente.get("/admin/status",
                                headers={"X-Private-Proxy": "secreto-de-prueba-bastante-largo"})
        assert respuesta.status_code == 200
    finally:
        monkeypatch.delenv("PRIVATE_PROXY_SECRET")
        get_settings.cache_clear()


def test_sin_secreto_privado_no_se_pide_nada():
    assert TestClient(app).get("/admin/status").status_code == 200
