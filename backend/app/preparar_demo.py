"""Guarda el SQL de las preguntas de ejemplo, para que la demo las responda sin llamar a la IA.

Se corre una vez en local, con la configuración que apunta a la base de la demo:
    cd backend && uv run python -m app.preparar_demo postgresql rnacentral

Gasta una o dos llamadas a la IA por pregunta. Cada SQL pasa por security/ y se ejecuta una
vez antes de guardarlo: si falla, esa pregunta queda sin SQL y en la demo usa la IA.
"""

import argparse
import sys

from app.agent.examples import guardar_consultas, preguntas_de_ejemplo
from app.agent.llm import ErrorIA
from app.agent.service import ErrorConsulta, ejecutar_guardado, generar_sin_ejecutar
from app.agent.sql_generator import PreguntaSinRespuesta
from app.db import reglas as db_reglas
from app.db.bases import abrir, listar_perfiles
from app.db.engine import get_app_engine
from app.db.schema import describir_esquema, leer_esquema
from app.security.audit import crear_auditor
from app.security.validator import SQLNoPermitido


def preparar(nombre: str) -> int:
    """Devuelve cuántas preguntas quedaron con su SQL."""
    perfil = next((p for p in listar_perfiles(get_app_engine()) if p.nombre == nombre), None)
    if perfil is None:
        raise SystemExit(f"No hay una base activa llamada {nombre}.")
    base = abrir(perfil)
    reglas_engine = db_reglas.get_rules_engine()
    preguntas = preguntas_de_ejemplo(reglas_engine, nombre, describir_esquema(leer_esquema(base)))
    if not preguntas:
        print(f"{nombre}: la IA no propuso preguntas; probá de nuevo en un rato.")
        return 0
    with reglas_engine.connect() as conn:
        reglas = db_reglas.leer(conn, nombre)
    auditar = crear_auditor(get_app_engine(), nombre, "web")
    consultas: list[str | None] = []
    for pregunta in preguntas:
        try:
            sql = generar_sin_ejecutar(pregunta, base, auditar, reglas)
            filas = len(ejecutar_guardado(sql, pregunta, base, auditar).resultado.filas)
        except (ErrorIA, PreguntaSinRespuesta, SQLNoPermitido, ErrorConsulta) as error:
            print(f"  ✗ {pregunta}: {error}")
            consultas.append(None)
            continue
        print(f"  ✓ {pregunta} ({filas} filas)")
        consultas.append(sql)
    guardar_consultas(reglas_engine, nombre, consultas)
    return sum(sql is not None for sql in consultas)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("bases", nargs="+", help="nombres de los perfiles, como en la tabla")
    for nombre in parser.parse_args().bases:
        print(f"{nombre}:")
        listas = preparar(nombre)
        print(f"{nombre}: {listas} preguntas con su SQL guardado.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
