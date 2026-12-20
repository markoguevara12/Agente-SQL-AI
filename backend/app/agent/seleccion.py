"""Con muchas tablas, al modelo le llegan completas solo las que sirven para la pregunta.

Con el esquema entero, un modelo chico pierde tablas en el medio de un texto tan largo, y
cada pregunta gasta mucho de la cuota de la IA. Las demás tablas van solo por nombre, para que
el modelo sepa que existen y pueda pedirlas.
"""

import re
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache

from app.db.schema import Tabla, describir_esquema

# Palabras que no dicen nada de qué tabla hace falta
VACIAS = frozenset("""
    que cual cuales cuanto cuantos cuanta cuantas como donde cuando por para con sin los las
    del una uno unos unas sus esa ese esas esos este esta estos estas hay mas menos entre sobre
    cada todo todos toda todas the and for with from mostrame dame decime listar lista total
    promedio cantidad numero tabla tablas datos dato valor valores
""".split())
PARECIDO = 0.8  # cromosoma ~ chromosome, gen ~ gene

# Peso de cada lugar donde aparece una palabra de la pregunta
EN_NOMBRE, EN_COLUMNA, EN_COMENTARIO = 3, 2, 1


def _sin_tildes(texto: str) -> str:
    return unicodedata.normalize("NFD", texto).encode("ascii", "ignore").decode().lower()


def _raiz(palabra: str) -> str:
    """Plural a singular, lo justo para comparar: regiones → region, exones → exon."""
    if len(palabra) > 5 and palabra.endswith("es"):
        return palabra[:-2]
    if len(palabra) > 3 and palabra.endswith("s"):
        return palabra[:-1]
    return palabra


def palabras(texto: str) -> set[str]:
    """Palabras útiles de un texto. Los nombres con _ se parten: exon_count → exon, count."""
    return {_raiz(p) for p in re.split(r"[^a-z0-9]+", _sin_tildes(texto))
            if len(p) >= 3 and p not in VACIAS}


@lru_cache(maxsize=50_000)
def _coinciden(a: str, b: str) -> bool:
    if a == b:
        return True
    corta, larga = sorted((a, b), key=len)
    if len(corta) >= 4 and larga.startswith(corta):  # pseudogen ~ pseudogene
        return True
    return (abs(len(a) - len(b)) <= 3 and a[0] == b[0]
            and SequenceMatcher(None, a, b).ratio() >= PARECIDO)


def _puntaje(buscadas: set[str], tabla: Tabla) -> int:
    lugares = [(palabras(tabla.nombre), EN_NOMBRE)]
    lugares += [(palabras(c.nombre), EN_COLUMNA) for c in tabla.columnas]
    textos = " ".join([tabla.comentario or "", *(c.comentario or "" for c in tabla.columnas)])
    lugares.append((palabras(textos), EN_COMENTARIO))
    total = 0
    for buscada in buscadas:
        total += max((peso for encontradas, peso in lugares
                      if any(_coinciden(buscada, e) for e in encontradas)), default=0)
    return total


def elegir_tablas(
    texto: str, tablas: tuple[Tabla, ...], maximo: int, nombradas: set[str] = frozenset()
) -> set[str]:
    """Hasta maximo tablas: las que más se parecen al texto y las unidas a ellas por llaves.

    nombradas entran siempre: las del SQL anterior en una repregunta, o las que pidió el modelo.
    """
    if len(tablas) <= maximo:
        return {t.nombre for t in tablas}
    existentes = {t.nombre for t in tablas}
    elegidas = [n for n in sorted(nombradas) if n in existentes]
    buscadas = palabras(texto)
    puntajes = sorted(((p, t.nombre) for t in tablas if (p := _puntaje(buscadas, t)) > 0),
                      key=lambda par: (-par[0], par[1]))
    # La mitad para las más parecidas; el resto, para sus vecinas y las que siguen
    for _, nombre in puntajes[:max(1, maximo // 2)]:
        if nombre not in elegidas:
            elegidas.append(nombre)
    por_nombre = {t.nombre: t for t in tablas}
    vecinas = []
    for nombre in list(elegidas):
        tabla = por_nombre[nombre]
        vecinas += [f.tabla for f in tabla.foraneas]
        vecinas += [t.nombre for t in tablas if any(f.tabla == nombre for f in t.foraneas)]
    # Sin coincidencias, las más conectadas: suelen ser las centrales del modelo de datos
    conectadas = sorted(tablas, key=lambda t: (-sum(
        (f.tabla == t.nombre) + (o.nombre == t.nombre) for o in tablas for f in o.foraneas),
        t.nombre))
    for nombre in [*vecinas, *(n for _, n in puntajes), *(t.nombre for t in conectadas)]:
        if len(elegidas) >= maximo:
            break
        if nombre in existentes and nombre not in elegidas:
            elegidas.append(nombre)
    return set(elegidas[:max(maximo, len(nombradas))])


def describir_seleccion(tablas: tuple[Tabla, ...], elegidas: set[str]) -> str:
    """Las elegidas completas, y las demás solo por nombre."""
    completas = tuple(t for t in tablas if t.nombre in elegidas)
    texto = describir_esquema(completas)
    otras = [t.nombre for t in tablas if t.nombre not in elegidas]
    if otras:
        texto += ("\n\nOTRAS TABLAS (existen, pero sus columnas no están acá; si necesitás "
                  "alguna, pedila):\n" + ", ".join(otras))
    return texto


def mencionadas(texto: str, tablas: tuple[Tabla, ...]) -> set[str]:
    """Tablas del catálogo nombradas en un texto del modelo."""
    nombres = set(re.findall(r"[A-Za-z_][A-Za-z0-9_$#]*", texto))
    return {t.nombre for t in tablas if t.nombre in nombres or t.nombre.lower() in nombres}
