"""Lleva las reglas de negocio al prompt y entiende las que el usuario dicta en el chat."""

import json
from decimal import Decimal

from pydantic import ValidationError

from app.db.reglas import Grupo, Regla, ReglaNueva, Reglas

MARCA = "REGLA:"

COMO_DICTAR = """\
Reglas dictadas por el usuario:
- Si el mensaje no pregunta nada, sino que define un criterio para respuestas futuras («para Deck,
  avisame cuando queden menos de 20», «un cliente inactivo es el que no compra hace 60 días»),
  no escribas SQL. Respondé solo, en una línea:
  REGLA: {"tipo": ..., "valor": ..., "grupo": ..., "codigo": ..., "patrones": [...]}
- tipo: stock_minimo (avisar con menos de valor unidades; «20 o menos» es 21), cliente_inactivo
  (más de valor días sin comprar) o venta_grande (monto de valor o más).
- grupo: el nombre con que el usuario llama a esos productos. codigo: un código de producto
  puntual. Como mucho uno de los dos; null si la regla vale para todo.
- patrones: solo si el grupo no está en la lista de grupos. Códigos exactos o prefijos terminados
  en asterisco («ABC-*») que haya dado el usuario o que se deduzcan sin duda de los comentarios del
  esquema. Si no los sabés, [].
- Si define un criterio sin dar el número, o de otro tipo, respondé con el formato de pregunta
  que no se puede responder, y decí qué falta.
- Pedir una lista o un dato («mostrame lo que tiene menos de 20 unidades») es una pregunta."""

SIN_REGLA_DE_STOCK = """\
- Próximo a agotarse: existencias por debajo del mínimo de inventario de la base. Si el esquema no
  tiene un mínimo, las que no cubren 15 días al ritmo de ventas de los últimos 90."""


class ReglaNoEntendida(Exception):
    """El mensaje se le muestra al usuario."""


def interpretar(respuesta: str) -> ReglaNueva | None:
    """La regla que dictó el usuario, o None si la respuesta del modelo no es una regla."""
    texto = respuesta.strip().removeprefix("```json").strip("`").strip()
    if not texto.startswith(MARCA):
        return None
    try:
        datos, _ = json.JSONDecoder().raw_decode(texto.removeprefix(MARCA).strip())
        if isinstance(datos, dict) and datos.get("codigo"):
            datos.pop("patrones", None)  # el modelo a veces repite ahí el código
        return ReglaNueva.model_validate(datos)
    except (ValueError, ValidationError) as error:
        raise ReglaNoEntendida("No entendí la regla. Probá con algo como «para Bebidas, avisame "
                               "cuando queden menos de 20», o creala en la página Reglas.") from error


def describir(reglas: Reglas) -> str:
    """Texto para el prompt. El orden de prioridad se resuelve acá, no lo decide el modelo."""
    lineas = []
    if reglas.grupos:
        lineas.append("- Grupos de productos, según su código:")
        lineas += [f"  - {g.nombre}: {_codigos(g)}" for g in reglas.grupos]
    de_stock = [r for r in reglas.reglas if r.tipo == "stock_minimo"]
    lineas += _stock(de_stock, reglas.grupos) if de_stock else [SIN_REGLA_DE_STOCK]
    for regla in reglas.reglas:
        if regla.tipo == "cliente_inactivo":
            lineas.append(f"- Cliente inactivo: el que pasó más de {_numero(regla.valor)} días "
                          "sin comprar.")
        elif regla.tipo == "venta_grande":
            lineas.append(f"- Venta grande: la de un total de {_numero(regla.valor)} o más.")
    return "\n".join(lineas)


def _stock(reglas: list[Regla], grupos: tuple[Grupo, ...]) -> list[str]:
    por_id = {g.id: g for g in grupos}
    puntuales = [r for r in reglas if r.codigo]
    # Si un producto está en dos grupos, gana el límite más alto: es el que avisa antes
    de_grupo = sorted((r for r in reglas if r.grupo_id), key=lambda r: r.valor, reverse=True)
    general = next((r for r in reglas if not r.codigo and not r.grupo_id), None)

    casos = [f"código {r.codigo}: {_numero(r.valor)}" for r in puntuales]
    casos += [f"grupo {por_id[r.grupo_id].nombre}, {_codigos(por_id[r.grupo_id])}: "
              f"{_numero(r.valor)}" for r in de_grupo]
    casos.append("los demás: " + (_numero(general.valor) if general else
                 "el mínimo de inventario de la base; si el esquema no lo tiene, dejalos afuera"))
    return [
        "- Próximo a agotarse, por agotarse, stock bajo o por debajo del mínimo: existencias "
        "menores que el límite del producto. Estos límites reemplazan al mínimo de la base.",
        "  Armá el límite con un CASE sobre UPPER del código del producto, en este orden, y "
        "mostralo en una columna:",
        *(f"  {i}. {caso}" for i, caso in enumerate(casos, 1)),
    ]


def _codigos(grupo: Grupo) -> str:
    prefijos = [p[:-1] for p in grupo.patrones if p.endswith("*")]
    exactos = [p for p in grupo.patrones if not p.endswith("*")]
    partes = []
    if prefijos:
        partes.append("códigos que empiezan con " + " o ".join(f"'{p}'" for p in prefijos))
    if exactos:
        partes.append("códigos " + ", ".join(f"'{c}'" for c in exactos))
    return " y ".join(partes)


def _numero(valor: Decimal) -> str:
    return f"{valor:f}".rstrip("0").rstrip(".") if "." in f"{valor:f}" else f"{valor:f}"
