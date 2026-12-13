"""Grupos de productos y reglas de negocio de cada base, guardados en la base propia de la app."""

import re
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import URL, Connection, Engine, create_engine, text
from sqlalchemy.exc import IntegrityError

from app.config import get_settings

Tipo = Literal["stock_minimo", "cliente_inactivo", "venta_grande"]

NOMBRE = re.compile(r"[^\W_][\w .&/-]{0,39}")
CODIGO = re.compile(r"[A-Z0-9][A-Z0-9._/-]{0,38}")


class ErrorRegla(Exception):
    """El mensaje se le muestra al usuario."""


class NoExiste(ErrorRegla):
    pass


def _nombre(valor: str) -> str:
    valor = " ".join(valor.split())
    if not NOMBRE.fullmatch(valor):
        raise ValueError("El nombre del grupo lleva hasta 40 letras, números, espacios o guiones.")
    return valor


def _codigo(valor: str) -> str:
    """Los códigos se guardan en mayúsculas, y así se comparan."""
    valor = valor.strip().upper()
    if not CODIGO.fullmatch(valor):
        raise ValueError(f"«{valor[:40]}» no es un código válido: usá letras, números, guiones, "
                         "puntos o barras, sin espacios.")
    return valor


def _patron(valor: str) -> str:
    valor = valor.strip()
    return _codigo(valor[:-1]) + "*" if valor.endswith("*") else _codigo(valor)


Nombre = Annotated[str, AfterValidator(_nombre)]
Codigo = Annotated[str, AfterValidator(_codigo)]
# dict.fromkeys quita los repetidos sin cambiar el orden
Patrones = Annotated[list[Annotated[str, AfterValidator(_patron)]], Field(max_length=200),
                     AfterValidator(lambda patrones: list(dict.fromkeys(patrones)))]


class ReglaNueva(BaseModel):
    """Regla escrita por el usuario o propuesta por la IA. La API usa los alias en inglés."""

    model_config = ConfigDict(populate_by_name=True)

    tipo: Tipo = Field(alias="type")
    valor: Decimal = Field(alias="value", gt=0, max_digits=14, decimal_places=2)
    grupo: Nombre | None = Field(default=None, alias="group")
    codigo: Codigo | None = Field(default=None, alias="code")
    # Solo para crear el grupo junto con la regla
    patrones: Patrones = Field(default=[], alias="patterns")

    @model_validator(mode="after")
    def _coherente(self):
        if self.grupo and self.codigo:
            raise ValueError("La regla se aplica a un grupo o a un código, no a los dos.")
        if self.patrones and not self.grupo:
            raise ValueError("Falta el nombre del grupo.")
        if self.tipo != "stock_minimo" and (self.grupo or self.codigo):
            raise ValueError("Las reglas de clientes y de ventas valen para toda la base.")
        if self.tipo != "venta_grande" and self.valor != self.valor.to_integral_value():
            raise ValueError("Las unidades y los días van sin decimales.")
        return self


@dataclass(frozen=True)
class Grupo:
    id: int
    nombre: str
    patrones: tuple[str, ...]


@dataclass(frozen=True)
class Regla:
    id: int
    tipo: Tipo
    valor: Decimal
    grupo_id: int | None
    codigo: str | None


@dataclass(frozen=True)
class Reglas:
    """Todo lo que el usuario definió para una base. Vacío es lo normal."""

    grupos: tuple[Grupo, ...] = ()
    reglas: tuple[Regla, ...] = ()


@lru_cache
def get_rules_engine() -> Engine:
    """Su usuario solo puede leer y cambiar los grupos y las reglas."""
    settings = get_settings()
    url = URL.create(
        "postgresql+psycopg",
        username=settings.postgres_rules_user,
        password=settings.postgres_rules_password.get_secret_value(),
        host=settings.postgres_host,
        port=settings.postgres_port,
        database=settings.app_db,
    )
    return create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 3})


def leer(conn: Connection, base: str) -> Reglas:
    grupos = conn.execute(text(
        "SELECT id, nombre, patrones FROM grupos WHERE base = :base ORDER BY lower(nombre)"),
        {"base": base})
    reglas = conn.execute(text(
        "SELECT id, tipo, valor, grupo_id, codigo FROM reglas WHERE base = :base ORDER BY tipo, id"),
        {"base": base})
    return Reglas(tuple(Grupo(g.id, g.nombre, tuple(g.patrones)) for g in grupos),
                  tuple(Regla(*r) for r in reglas))


def guardar(conn: Connection, base: str, nueva: ReglaNueva) -> None:
    """Crea la regla, y su grupo si trae los códigos. Si ya había una igual, cambia su valor."""
    grupo_id = None
    if nueva.grupo:
        grupo_id = conn.execute(text(
            "SELECT id FROM grupos WHERE base = :base AND lower(nombre) = lower(:nombre)"),
            {"base": base, "nombre": nueva.grupo}).scalar()
        if grupo_id and nueva.patrones:
            raise ErrorRegla(f"El grupo {nueva.grupo} ya existe. Sus códigos se cambian en Reglas.")
        if not grupo_id:
            if not nueva.patrones:
                raise ErrorRegla(f"Faltan los códigos del grupo {nueva.grupo}.")
            grupo_id = conn.execute(text(
                "INSERT INTO grupos (base, nombre, patrones) VALUES (:base, :nombre, :patrones) "
                "RETURNING id"),
                {"base": base, "nombre": nueva.grupo, "patrones": nueva.patrones}).scalar_one()
    conn.execute(text("""
        INSERT INTO reglas (base, tipo, grupo_id, codigo, valor)
        VALUES (:base, :tipo, :grupo_id, :codigo, :valor)
        ON CONFLICT (base, tipo, grupo_id, codigo) DO UPDATE SET valor = excluded.valor"""),
        {"base": base, "tipo": nueva.tipo, "grupo_id": grupo_id, "codigo": nueva.codigo,
         "valor": nueva.valor})


def cambiar_grupo(conn: Connection, base: str, id: int, nombre: str, patrones: list[str]) -> None:
    try:
        cambiados = conn.execute(text(
            "UPDATE grupos SET nombre = :nombre, patrones = :patrones "
            "WHERE id = :id AND base = :base"),
            {"id": id, "base": base, "nombre": nombre, "patrones": patrones}).rowcount
    except IntegrityError as error:
        raise ErrorRegla(f"Ya hay otro grupo llamado {nombre}.") from error
    if not cambiados:
        raise NoExiste("Ese grupo ya no existe. Recargá la página.")


def borrar_grupo(conn: Connection, base: str, id: int) -> None:
    """Sus reglas se borran con él."""
    _borrar(conn, "DELETE FROM grupos WHERE id = :id AND base = :base", base, id)


def borrar_regla(conn: Connection, base: str, id: int) -> None:
    _borrar(conn, "DELETE FROM reglas WHERE id = :id AND base = :base", base, id)


def _borrar(conn: Connection, sentencia: str, base: str, id: int) -> None:
    if not conn.execute(text(sentencia), {"id": id, "base": base}).rowcount:
        raise NoExiste("Eso ya no existe. Recargá la página.")
