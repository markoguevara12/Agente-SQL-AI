"""Única puerta de salida al modelo de IA. Ningún otro módulo llama a un proveedor."""

import logging
import os
import time

# Sin esto, LiteLLM descarga una lista de precios al importarse
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

import litellm  # noqa: E402

from app.config import get_settings  # noqa: E402

logger = logging.getLogger(__name__)

ESPERAS_SEGUNDOS = (2, 6)
TIEMPO_MAXIMO_SEGUNDOS = 60


class ErrorIA(Exception):
    """El mensaje se le muestra al usuario."""


class LimiteIA(ErrorIA):
    """El proveedor respondió 429 y los reintentos no alcanzaron."""


def completar(mensajes: list[dict[str, str]]) -> str:
    settings = get_settings()
    if settings.demo_mode:
        _contar_llamada()
    for espera in (*ESPERAS_SEGUNDOS, None):
        try:
            respuesta = litellm.completion(
                model=f"{settings.llm_provider}/{settings.llm_model}",
                messages=mensajes,
                api_key=settings.llm_api_key(),
                timeout=TIEMPO_MAXIMO_SEGUNDOS,
                num_retries=0,
            )
        except (litellm.RateLimitError, litellm.ServiceUnavailableError) as error:
            logger.warning("Modelo no disponible (%s)", type(error).__name__)
            if espera is not None:
                time.sleep(espera)
                continue
            if isinstance(error, litellm.RateLimitError):
                raise LimiteIA("Se alcanzó el límite de la capa gratuita de la IA. "
                               "Esperá un minuto y volvé a intentar.") from error
            raise ErrorIA("El servicio de IA está saturado. Probá de nuevo en un rato.") from error
        except litellm.AuthenticationError as error:
            logger.error("El proveedor de IA rechazó la clave: revisá <PROVEEDOR>_API_KEY")
            raise ErrorIA("La IA no está disponible por un problema de configuración del "
                          "servidor.") from error
        except Exception as error:
            # Solo el tipo: el texto del proveedor podría incluir la clave o el pedido
            logger.error("Falló la llamada al modelo: %s", type(error).__name__)
            raise ErrorIA("No se pudo consultar el servicio de IA.") from error

        contenido = respuesta.choices[0].message.content
        if not contenido:
            raise ErrorIA("La IA devolvió una respuesta vacía. Probá de nuevo.")
        return contenido
    raise AssertionError("inalcanzable")


def _contar_llamada() -> None:
    """En la demo, el sitio entero tiene un tope diario por debajo del límite gratuito."""
    from app.security.cuota import SinCuota, registrar_llamada

    try:
        registrar_llamada()
    except SinCuota as error:
        raise LimiteIA(str(error)) from error
