"""Qué bases responden, para el menú. Espera poco y recuerda el resultado unos segundos.

Una base apagada o lejana no traba el menú: si no contesta a tiempo, cuenta como que no
responde y la revisión sigue en segundo plano para la próxima vez.
"""

import logging
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor, wait

from sqlalchemy import literal, select

from app.db.bases import Perfil, abrir

logger = logging.getLogger(__name__)

ESPERA_SEGUNDOS = 1.5
RECUERDA_SEGUNDOS = 15

_hilos = ThreadPoolExecutor(max_workers=8, thread_name_prefix="revisar-base")
_candado = threading.Lock()
_vistos: dict[str, tuple[float, bool]] = {}  # nombre: (cuándo, respondió)
_en_curso: dict[str, Future] = {}


def _responde(perfil: Perfil) -> bool:
    try:
        with abrir(perfil).engine.connect() as conn:
            conn.execute(select(literal(1))).scalar_one()
        return True
    except Exception as error:  # cualquier fallo cuenta como que no responde
        logger.info("La base %s no responde: %s", perfil.nombre, type(error).__name__)
        return False


def _revisar(perfil: Perfil, en_uso: str | None) -> None:
    ok = _responde(perfil)
    if perfil.nombre != en_uso:
        abrir(perfil).engine.dispose()  # está en pausa: no queda una conexión abierta
    with _candado:
        _vistos[perfil.nombre] = (time.monotonic(), ok)
        _en_curso.pop(perfil.nombre, None)


def responden(perfiles: list[Perfil], en_uso: str | None = None) -> set[str]:
    """Los nombres de las que respondieron, en lo que tarda la más lenta o ESPERA_SEGUNDOS."""
    ahora, pendientes = time.monotonic(), []
    with _candado:
        for perfil in perfiles:
            visto = _vistos.get(perfil.nombre)
            if visto and ahora - visto[0] < RECUERDA_SEGUNDOS:
                continue
            futuro = _en_curso.get(perfil.nombre)
            if futuro is None:
                futuro = _hilos.submit(_revisar, perfil, en_uso)
                _en_curso[perfil.nombre] = futuro
            pendientes.append(futuro)
    wait(pendientes, timeout=ESPERA_SEGUNDOS)
    with _candado:
        return {p.nombre for p in perfiles if _vistos.get(p.nombre, (0, False))[1]}


def marcar(nombre: str, ok: bool) -> None:
    with _candado:
        _vistos[nombre] = (time.monotonic(), ok)


def olvidar() -> None:
    with _candado:
        _vistos.clear()
