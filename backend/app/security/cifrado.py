"""Cifrado de las contraseñas que se guardan desde la pantalla Conexiones."""

from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr

from app.config import get_settings


class ErrorCifrado(Exception):
    """El mensaje se le muestra al usuario."""


def _fernet() -> Fernet:
    llave = get_settings().connections_key
    if not llave or not llave.get_secret_value():
        raise ErrorCifrado("Falta CONNECTIONS_KEY en el archivo .env.")
    try:
        return Fernet(llave.get_secret_value())
    except ValueError as error:
        raise ErrorCifrado("CONNECTIONS_KEY no es una llave válida. Generá otra como indica "
                           ".env.example.") from error


def cifrar(clave: SecretStr) -> str:
    return _fernet().encrypt(clave.get_secret_value().encode()).decode()


def descifrar(cifrada: str) -> SecretStr:
    try:
        return SecretStr(_fernet().decrypt(cifrada.encode()).decode())
    except InvalidToken as error:
        raise ErrorCifrado("No se puede leer la contraseña guardada: CONNECTIONS_KEY cambió. "
                           "Volvé a escribirla en Conexiones.") from error
