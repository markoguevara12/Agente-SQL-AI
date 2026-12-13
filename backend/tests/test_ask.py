"""Flujo completo de /ask contra la base real, con el modelo simulado."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError

from app.agent import sql_generator
from app.agent.llm import LimiteIA
from app.api.ask import get_auditor
from app.api.rules import get_reglas
from app.db.executor import ejecutar_consulta
from app.db.reglas import Reglas
from app.db.schema import describir_esquema, leer_esquema
from app.main import app
from app.security.audit import ErrorAuditoria

client = TestClient(app)


@pytest.fixture(autouse=True)
def registros():
    """Reemplaza la auditoría por una lista, para no ensuciar la tabla real."""
    guardados = []
    app.dependency_overrides[get_auditor] = lambda: guardados.append
    app.dependency_overrides[get_reglas] = lambda: Reglas()
    yield guardados
    app.dependency_overrides.clear()


@pytest.fixture
def modelo(monkeypatch, engine):
    """Define las respuestas del modelo y guarda los mensajes que recibió."""
    recibidos = []

    def preparar(*respuestas):
        pendientes = list(respuestas)

        def completar(mensajes):
            recibidos.append(mensajes)
            resultado = pendientes.pop(0)
            if isinstance(resultado, Exception):
                raise resultado
            return resultado

        monkeypatch.setattr(sql_generator, "completar", completar)
        return recibidos

    return preparar


def preguntar(texto="¿Cuántas provincias hay?"):
    return client.post("/ask", json={"question": texto})


def test_pregunta_y_recibe_una_tabla(modelo):
    recibidos = modelo("```sql\nSELECT count(*) AS provincias FROM provincias;\n```")
    respuesta = preguntar()
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert cuerpo["columns"] == ["provincias"]
    assert cuerpo["rows"] == [[7]]
    assert cuerpo["truncated"] is False
    assert "SELECT" in cuerpo["sql"]
    assert recibidos[0][-1] == {"role": "user", "content": "¿Cuántas provincias hay?"}


def test_al_modelo_no_le_llegan_datos(modelo):
    recibidos = modelo("SELECT 1")
    preguntar()
    prompt = recibidos[0][0]["content"]
    assert "TABLA ventas" in prompt
    assert "Guanacaste" not in prompt


def test_la_pregunta_anterior_da_contexto(modelo):
    recibidos = modelo("SELECT 1")
    anterior = {"question": "¿Ventas en Limón?", "sql": "SELECT 2"}
    respuesta = client.post("/ask", json={"question": "¿Y en Heredia?", "previous": anterior})
    assert respuesta.status_code == 200
    assert [(m["role"], m["content"]) for m in recibidos[0][1:]] == [
        ("user", "¿Ventas en Limón?"), ("assistant", "SELECT 2"), ("user", "¿Y en Heredia?")]


def test_like_con_porcentaje_y_dos_puntos(modelo):
    modelo("SELECT nombre, '10:30' AS hora FROM provincias WHERE nombre LIKE 'San%'")
    assert preguntar().json()["rows"] == [["San José", "10:30"]]


def test_corrige_una_vez_si_la_columna_no_existe(modelo):
    recibidos = modelo("SELECT nombrre FROM provincias", "SELECT count(*) FROM provincias")
    assert preguntar().json()["rows"] == [[7]]
    assert "nombrre" in recibidos[1][-1]["content"]


def test_segundo_error_se_informa_con_el_sql(modelo):
    modelo("SELECT x FROM provincias", "SELECT y FROM provincias")
    respuesta = preguntar()
    assert respuesta.status_code == 422
    assert "y" in respuesta.json()["detail"]["sql"]


def test_un_error_que_cita_datos_no_vuelve_al_modelo(modelo):
    recibidos = modelo("SELECT nombre::int FROM provincias")
    respuesta = preguntar()
    assert respuesta.status_code == 422
    assert len(recibidos) == 1
    assert "Alajuela" not in respuesta.text and "San José" not in respuesta.text


@pytest.mark.parametrize("sql", ["DELETE FROM pagos", "SELECT 1; DROP TABLE pagos"])
def test_no_ejecuta_sql_peligroso(modelo, sql):
    modelo(sql)
    assert preguntar().status_code == 422
    modelo("SELECT count(*) > 0 FROM pagos")
    assert preguntar().json()["rows"] == [[True]]


def test_sin_respuesta_y_limite(modelo):
    modelo("SIN_RESPUESTA: No hay datos del clima.", LimiteIA("Esperá un minuto."))
    respuesta = preguntar()
    assert respuesta.status_code == 422
    assert respuesta.json()["detail"]["message"] == "No hay datos del clima."
    respuesta = preguntar()
    assert respuesta.status_code == 429
    assert respuesta.json()["detail"]["message"] == "Esperá un minuto."


def test_audita_la_consulta_ejecutada(modelo, registros):
    modelo("SELECT nombre FROM provincias")
    preguntar("¿Qué provincias hay?")
    [registro] = registros
    assert registro.pregunta == "¿Qué provincias hay?"
    assert registro.estado == "ejecutada"
    assert registro.modo == "consulta"
    assert "provincias" in registro.sql
    assert registro.filas == 7
    assert registro.duracion_ms >= 0


def test_audita_rechazos_con_el_sql_original(modelo, registros):
    modelo("DELETE FROM pagos", "SIN_RESPUESTA: No hay datos.", LimiteIA("Esperá."))
    for _ in range(3):
        preguntar()
    assert [(r.estado, r.sql) for r in registros] == [
        ("rechazada", "DELETE FROM pagos"), ("rechazada", None), ("error", None)]
    assert all(r.error for r in registros)


def test_audita_cada_intento(modelo, registros):
    modelo("SELECT nombrre FROM provincias", "SELECT nombre FROM provincias")
    preguntar()
    assert [r.estado for r in registros] == ["error", "ejecutada"]
    assert registros[0].error.startswith("42703")


def test_sin_auditoria_no_entrega_el_resultado(modelo):
    def falla(_):
        raise ErrorAuditoria("No se pudo registrar.")

    app.dependency_overrides[get_auditor] = lambda: falla
    modelo("SELECT nombre FROM provincias")
    respuesta = preguntar()
    assert respuesta.status_code == 503
    assert "Guanacaste" not in respuesta.text


@pytest.mark.parametrize("texto", ["", "   ", "x" * 501])
def test_pregunta_invalida(texto):
    assert preguntar(texto).status_code == 422


def test_tope_de_filas(postgres):
    resultado = ejecutar_consulta(postgres, "SELECT id FROM ventas", max_filas=10, max_segundos=15)
    assert len(resultado.filas) == 10
    assert resultado.truncado
    exacto = ejecutar_consulta(postgres, "SELECT id FROM provincias", max_filas=7, max_segundos=15)
    assert len(exacto.filas) == 7
    assert not exacto.truncado


def test_tiempo_maximo(postgres):
    with pytest.raises(DBAPIError) as error:
        ejecutar_consulta(postgres, "SELECT pg_sleep(5)", max_filas=1, max_segundos=1)
    assert error.value.orig.sqlstate == "57014"


def test_esquema_incluye_relaciones_y_valores_permitidos(postgres):
    texto = describir_esquema(leer_esquema(postgres))
    assert "FOREIGN KEY (cliente_id) REFERENCES clientes (id)" in texto
    assert "'anulada'" in texto
    assert "sinpe (SINPE Móvil)" in texto
