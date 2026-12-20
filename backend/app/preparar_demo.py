"""Guarda el SQL de las preguntas de ejemplo, para que la demo las responda sin llamar a la IA.

Se corre una vez en local, con la configuración que apunta a la base de la demo:
    cd backend && uv run python -m app.preparar_demo postgresql
    cd backend && uv run python -m app.preparar_demo postgresql --preguntas ../database/demo/pura_vida.txt
    cd backend && uv run python -m app.preparar_demo rnacentral --preguntas ../database/demo/rnacentral.txt

Sin --preguntas usa las que ya propuso la IA para esa base; con él, las del archivo (una por
línea). Las preguntas que ya tienen SQL guardado se vuelven a probar sin IA; las nuevas gastan
una o dos llamadas (con --rehacer, todas). Cada consulta pasa por security/ y se ejecuta una vez
antes de guardarla: si una parte falla, esa pregunta queda sin SQL y en la demo usa la IA. Una
pregunta puede tener varias partes (hasta cinco consultas).
"""

import argparse
import sys
from pathlib import Path

from app.agent.examples import (
    CANTIDAD, guardar_consultas, huella_de, partes_guardadas, preguntas_de_ejemplo,
)
from app.agent.llm import ErrorIA
from app.agent.service import ErrorConsulta, Respuestas, ejecutar_guardado, generar_partes
from app.agent.sql_generator import ParteSQL, PreguntaSinRespuesta
from app.db import reglas as db_reglas
from app.db.bases import abrir, listar_perfiles
from app.db.engine import get_app_engine
from app.db.schema import describir_esquema, leer_esquema
from app.security.audit import crear_auditor
from app.security.validator import SQLNoPermitido


def leer_preguntas(archivo: Path) -> list[str]:
    preguntas = [linea.strip() for linea in archivo.read_text(encoding="utf-8").splitlines()
                 if linea.strip() and not linea.startswith("#")]
    if not 1 <= len(preguntas) <= CANTIDAD:
        raise SystemExit(f"{archivo}: hacen falta entre 1 y {CANTIDAD} preguntas.")
    return preguntas


def preparar(nombre: str, propias: list[str] | None = None, rehacer: bool = False) -> int:
    """Devuelve cuántas preguntas quedaron con su SQL."""
    perfil = next((p for p in listar_perfiles(get_app_engine()) if p.nombre == nombre), None)
    if perfil is None:
        raise SystemExit(f"No hay una base activa llamada {nombre}.")
    base = abrir(perfil)
    reglas_engine = db_reglas.get_rules_engine()
    esquema = describir_esquema(leer_esquema(base))
    preguntas = propias or preguntas_de_ejemplo(reglas_engine, nombre, esquema)
    if not preguntas:
        print(f"{nombre}: la IA no propuso preguntas; probá de nuevo en un rato.")
        return 0
    with reglas_engine.connect() as conn:
        reglas = db_reglas.leer(conn, nombre)
    auditar = crear_auditor(get_app_engine(), nombre, "web")
    consultas: list[list[ParteSQL] | None] = []
    for pregunta in preguntas:
        guardadas = None if rehacer else partes_guardadas(reglas_engine, nombre, pregunta)
        consultas.append(_probar(pregunta, base, auditar, reglas, guardadas))
    guardar_consultas(reglas_engine, nombre, preguntas, huella_de(esquema), consultas)
    return sum(partes is not None for partes in consultas)


def _probar(pregunta, base, auditar, reglas, guardadas=None) -> list[ParteSQL] | None:
    """Con partes ya guardadas, solo las vuelve a probar: no gasta IA."""
    try:
        partes = guardadas or generar_partes(pregunta, base, auditar, reglas)
        respuesta = ejecutar_guardado(partes, pregunta, base, auditar)
    except (ErrorIA, PreguntaSinRespuesta, SQLNoPermitido, ErrorConsulta) as error:
        print(f"  ✗ {pregunta}: {error}")
        return None
    if isinstance(respuesta, Respuestas):
        fallidas = [p for p in respuesta.partes if p.error]
        if fallidas:
            print(f"  ✗ {pregunta}: {fallidas[0].titulo or 'una parte'}: {fallidas[0].error}")
            return None
        detalle = ", ".join(f"{p.titulo or 'parte'}: {len(p.resultado.filas)} filas"
                            for p in respuesta.partes)
        print(f"  ✓ {pregunta} ({len(partes)} partes: {detalle})")
    else:
        print(f"  ✓ {pregunta} ({len(respuesta.resultado.filas)} filas)")
    return partes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("bases", nargs="+", help="nombres de los perfiles, como en la tabla")
    parser.add_argument("--preguntas", type=Path,
                        help="archivo con las preguntas, una por línea (con una sola base)")
    parser.add_argument("--rehacer", action="store_true",
                        help="genera de nuevo con la IA también las que ya tienen SQL")
    args = parser.parse_args()
    if args.preguntas and len(args.bases) > 1:
        parser.error("--preguntas va con una sola base")
    propias = leer_preguntas(args.preguntas) if args.preguntas else None
    for nombre in args.bases:
        print(f"{nombre}:")
        listas = preparar(nombre, propias, args.rehacer)
        print(f"{nombre}: {listas} preguntas con su SQL guardado.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
