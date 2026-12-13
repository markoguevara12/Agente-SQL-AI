"""Relaciones entre tablas: las declaradas y las que se deducen por nombres de columnas."""

from dataclasses import dataclass

from app.db.schema import Tabla


@dataclass(frozen=True)
class Relacion:
    tabla: str
    columnas: tuple[str, ...]
    tabla_destino: str
    columnas_destino: tuple[str, ...]
    deducida: bool


def listar_relaciones(tablas: tuple[Tabla, ...]) -> list[Relacion]:
    declaradas = [
        Relacion(t.nombre, f.columnas, f.tabla, f.columnas_destino, deducida=False)
        for t in tablas for f in t.foraneas
    ]
    return declaradas + _deducir(tablas)


def _deducir(tablas: tuple[Tabla, ...]) -> list[Relacion]:
    """cliente_id → clientes.id, si el tipo coincide y la columna no tiene llave foránea."""
    por_nombre = {t.nombre.lower(): t for t in tablas}
    deducidas = []
    for tabla in tablas:
        con_llave = {c for f in tabla.foraneas for c in f.columnas}
        for columna in tabla.columnas:
            base = _nombre_base(columna.nombre)
            if columna.nombre in con_llave or not base:
                continue
            for candidata in (base, f"{base}s", f"{base}es"):
                destino = por_nombre.get(candidata)
                if destino and _apunta_a(tabla, columna, destino):
                    deducidas.append(Relacion(
                        tabla.nombre, (columna.nombre,), destino.nombre, destino.llave_primaria,
                        deducida=True))
                    break
    return deducidas


def _nombre_base(columna: str) -> str | None:
    """cliente_id, id_cliente → cliente."""
    nombre = columna.lower()
    if nombre.endswith("_id"):
        return nombre.removesuffix("_id")
    if nombre.startswith("id_"):
        return nombre.removeprefix("id_")
    return None


def _apunta_a(tabla: Tabla, columna, destino: Tabla) -> bool:
    if len(destino.llave_primaria) != 1:
        return False
    # La propia llave de la tabla (clientes.cliente_id) no es una relación
    if destino.nombre == tabla.nombre and columna.nombre in tabla.llave_primaria:
        return False
    [tipo] = [c.tipo for c in destino.columnas if c.nombre == destino.llave_primaria[0]]
    return _familia(tipo) == _familia(columna.tipo)


def _familia(tipo: str) -> str:
    nombre = tipo.split("(")[0].upper()
    return "ENTERO" if nombre in {
        "INTEGER", "INT", "BIGINT", "SMALLINT", "TINYINT", "NUMERIC", "NUMBER"} else nombre
