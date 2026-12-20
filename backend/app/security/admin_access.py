"""Acceso al modo administrador: apagado por defecto y protegido con una clave.

En la demo pública se entra sin clave, porque lo que se aprueba se ejecuta y se revierte.
"""

import hmac
from typing import Annotated

from fastapi import Header

from app.api.errors import http_error
from app.config import get_settings


def exigir_administrador(x_admin_key: Annotated[str, Header()] = "") -> None:
    settings = get_settings()
    if not settings.admin_enabled:
        raise http_error(404, "El modo administrador está desactivado.")
    if settings.demo_mode:
        return  # abierto en la demo: todo lo que se aprueba se revierte
    clave = settings.admin_key.get_secret_value() if settings.admin_key else ""
    # compare_digest tarda lo mismo acierte o no: no da pistas sobre la clave
    if not clave or not hmac.compare_digest(x_admin_key.encode(), clave.encode()):
        raise http_error(401, "La clave de administrador no es correcta.")
