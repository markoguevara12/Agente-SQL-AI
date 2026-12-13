from types import SimpleNamespace

import litellm
import pytest

from app.agent import llm
from app.agent.sql_generator import PreguntaSinRespuesta, extraer_sql

LIMITE = litellm.RateLimitError("clave_x", llm_provider="gemini", model="m")
SATURADO = litellm.ServiceUnavailableError("clave_x", llm_provider="gemini", model="m")


def respuesta(texto):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=texto))])


@pytest.fixture
def simular(monkeypatch):
    """Reemplaza al proveedor por una lista de resultados y registra las esperas."""
    esperas = []
    monkeypatch.setattr(llm.time, "sleep", esperas.append)

    def preparar(*resultados):
        pendientes = list(resultados)

        def completion(**_):
            resultado = pendientes.pop(0)
            if isinstance(resultado, Exception):
                raise resultado
            return respuesta(resultado)

        monkeypatch.setattr(llm.litellm, "completion", completion)
        return esperas

    return preparar


def test_reintenta_ante_429_y_responde(simular):
    esperas = simular(LIMITE, SATURADO, "SELECT 1")
    assert llm.completar([]) == "SELECT 1"
    assert esperas == [2, 6]


def test_429_persistente_da_un_mensaje_claro(simular):
    simular(LIMITE, LIMITE, LIMITE)
    with pytest.raises(llm.LimiteIA, match="límite de la capa gratuita"):
        llm.completar([])


@pytest.mark.parametrize("fallo", [
    litellm.AuthenticationError("clave_x", llm_provider="gemini", model="m"),
    RuntimeError("clave_x"),
    "",
])
def test_otros_fallos_no_se_reintentan_ni_filtran_detalles(simular, fallo, caplog):
    esperas = simular(fallo)
    with pytest.raises(llm.ErrorIA) as error:
        llm.completar([])
    assert esperas == []
    assert "clave_x" not in str(error.value)
    assert "clave_x" not in caplog.text


@pytest.mark.parametrize("texto", [
    "SELECT 1",
    "```sql\nSELECT 1\n```",
    "Acá va:\n```\nSELECT 1\n```\nListo.",
])
def test_extraer_sql(texto):
    assert extraer_sql(texto) == "SELECT 1"


def test_pregunta_sin_respuesta():
    with pytest.raises(PreguntaSinRespuesta, match="^No hay datos del clima.$"):
        extraer_sql("SIN_RESPUESTA: No hay datos del clima.")
