"""Tope de uso de la IA en la demo pública: por visitante y para todo el sitio.

Los contadores van en agente_app, para que no se pierdan cuando Render duerme y despierta.
Del visitante se guarda un hash de su IP, no la IP.
"""

import hashlib
import hmac
import logging
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy import Connection, text
from sqlalchemy.exc import SQLAlchemyError

from app.api.errors import http_error
from app.config import get_settings
from app.db.engine import get_app_engine

logger = logging.getLogger(__name__)

CONSERVAR = timedelta(days=2)
# Un solo candado para contar y anotar: dos pedidos a la vez no pasan los dos por el último lugar
CANDADO = 72_617_001


class SinCuota(Exception):
    """El mensaje se le muestra al visitante."""


def visitante(
    request: Request,
    x_client_ip: Annotated[str, Header()] = "",
    x_demo_proxy: Annotated[str, Header()] = "",
) -> str:
    """La IP del visitante. Next la reenvía; sin el secreto compartido, no se le cree."""
    settings = get_settings()
    secreto = settings.demo_proxy_secret
    clave = secreto.get_secret_value() if secreto else ""
    if clave and x_client_ip and hmac.compare_digest(x_demo_proxy.encode(), clave.encode()):
        ip = x_client_ip.split(",")[0].strip()
    else:
        ip = request.client.host if request.client else "desconocido"
    # Con una sal secreta, el hash no se puede revertir probando todas las IP. La exige la demo,
    # que es donde se guarda; fuera de ella este valor no se usa
    sal = settings.demo_ip_salt.get_secret_value() if settings.demo_ip_salt else ""
    return hmac.new(sal.encode(), ip.encode(), hashlib.sha256).hexdigest()


def _cuando(desde: datetime, ventana: timedelta, ahora: datetime) -> str:
    minutos = max(1, round((desde + ventana - ahora).total_seconds() / 60))
    if minutos < 60:
        return f"en {minutos} {'minuto' if minutos == 1 else 'minutos'}"
    horas = round(minutos / 60)
    return f"en unas {horas} horas" if horas > 1 else "en una hora"


def _bloquear(conn: Connection) -> datetime:
    conn.execute(text("SELECT pg_advisory_xact_lock(:c)"), {"c": CANDADO})
    conn.execute(text("DELETE FROM uso_ia WHERE momento < now() - make_interval(days => 2)"))
    return conn.execute(text("SELECT now()")).scalar_one()


EJEMPLOS = " Mientras tanto, las preguntas de ejemplo del inicio siguen funcionando."


def registrar_pregunta(quien: str) -> None:
    """Anota una pregunta del visitante, o avisa cuándo podrá volver a preguntar."""
    settings = get_settings()
    with get_app_engine().begin() as conn:
        ahora = _bloquear(conn)
        momentos = conn.execute(text(
            "SELECT momento FROM uso_ia WHERE tipo = 'pregunta' AND visitante = :v "
            "AND momento > now() - interval '1 day' ORDER BY momento"), {"v": quien}).scalars().all()
        ultima_hora = [m for m in momentos if m > ahora - timedelta(hours=1)]
        if len(momentos) >= settings.demo_preguntas_por_dia:
            cuando = _cuando(momentos[-settings.demo_preguntas_por_dia], timedelta(days=1), ahora)
            raise SinCuota(f"Llegaste a las {settings.demo_preguntas_por_dia} preguntas por día "
                           f"de la demo. Podés volver a preguntar {cuando}." + EJEMPLOS)
        if len(ultima_hora) >= settings.demo_preguntas_por_hora:
            cuando = _cuando(ultima_hora[-settings.demo_preguntas_por_hora], timedelta(hours=1),
                             ahora)
            raise SinCuota(f"Llegaste a las {settings.demo_preguntas_por_hora} preguntas por hora "
                           f"de la demo. Podés volver a preguntar {cuando}." + EJEMPLOS)
        conn.execute(text("INSERT INTO uso_ia (tipo, visitante) VALUES ('pregunta', :v)"),
                     {"v": quien})


def registrar_llamada() -> None:
    """Anota una llamada al modelo, o la frena si el sitio llegó a su tope del día."""
    settings = get_settings()
    with get_app_engine().begin() as conn:
        ahora = _bloquear(conn)
        momentos = conn.execute(text(
            "SELECT momento FROM uso_ia WHERE tipo = 'llamada' "
            "AND momento > now() - interval '1 day' ORDER BY momento")).scalars().all()
        if len(momentos) >= settings.demo_llamadas_por_dia:
            cuando = _cuando(momentos[-settings.demo_llamadas_por_dia], timedelta(days=1), ahora)
            raise SinCuota("La demo llegó a su límite de uso de la IA por hoy. Vuelve a estar "
                           f"disponible {cuando}." + EJEMPLOS)
        conn.execute(text("INSERT INTO uso_ia (tipo) VALUES ('llamada')"))


def cuota_de_preguntas(quien: Annotated[str, Depends(visitante)]) -> None:
    """Para las rutas que usan la IA. Fuera de la demo no cuenta nada."""
    cobrar_pregunta(quien)


def cobrar_pregunta(quien: str) -> None:
    if not get_settings().demo_mode:
        return
    try:
        registrar_pregunta(quien)
    except SinCuota as error:
        raise http_error(429, str(error)) from error
    except SQLAlchemyError as error:
        # Sin contadores no hay tope: en la demo es mejor no responder
        logger.error("No se pudo registrar el uso de la IA: %s", type(error).__name__)
        raise http_error(503, "No hay conexión con agente_app, la base propia de la app.") from error
