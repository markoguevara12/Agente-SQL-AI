"""Esquemas grandes: al modelo le llegan las tablas de la pregunta, y puede pedir otras."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.agent import service, sql_generator
from app.agent.seleccion import describir_seleccion, elegir_tablas, mencionadas, palabras
from app.agent.sql_generator import FaltanTablas, ParteSQL, PreguntaSinRespuesta, extraer_partes
from app.api.ask import get_auditor
from app.api.rules import get_reglas
from app.db.reglas import Reglas
from app.db.schema import Columna, LlaveForanea, Tabla
from app.main import app
from app.security.validator import SQLNoPermitido

client = TestClient(app)


def tabla(nombre, columnas=("id",), foraneas=(), comentario=None):
    return Tabla(nombre, comentario, tuple(Columna(c, "INTEGER", None) for c in columnas),
                 ("id",), tuple(foraneas), ())


# Una base como RNAcentral: cientos de tablas, en inglés
GRANDE = (
    *(tabla(f"load_tmp_{i:03}", ("id", "urs", "taxid")) for i in range(290)),
    tabla("ensembl_assembly", ("assembly_id", "common_name")),
    tabla("ensembl_pseudogene_regions",
          ("id", "gene", "chromosome", "region_start", "exon_count", "assembly_id"),
          [LlaveForanea(("assembly_id",), "ensembl_assembly", ("assembly_id",))]),
    tabla("ensembl_pseudogene_exons", ("id", "region_id", "exon_start")),
)


def test_palabras_sin_tildes_ni_plurales():
    assert palabras("¿Regiones por cromosoma y exones?") == {"region", "cromosoma", "exon"}
    assert palabras("exon_count") == {"exon", "count"}


def test_elige_las_tablas_de_la_pregunta():
    pregunta = ("total de regiones y promedio de exones, regiones por cromosoma y los 10 "
                "pseudogenes con más exones")
    elegidas = elegir_tablas(pregunta, GRANDE, 30)
    assert {"ensembl_pseudogene_regions", "ensembl_pseudogene_exons"} <= elegidas
    assert "ensembl_assembly" in elegidas  # unida por llave: permite el JOIN
    assert len(elegidas) <= 30


def test_una_base_chica_va_entera():
    chica = GRANDE[-3:]
    assert elegir_tablas("cualquier cosa", chica, 30) == {t.nombre for t in chica}


def test_las_nombradas_entran_siempre():
    assert "load_tmp_007" in elegir_tablas("pseudogenes", GRANDE, 5, {"load_tmp_007"})


def test_las_demas_van_solo_por_nombre():
    texto = describir_seleccion(GRANDE, {"ensembl_pseudogene_regions"})
    assert "TABLA ensembl_pseudogene_regions" in texto
    assert "TABLA load_tmp_001" not in texto
    assert "load_tmp_001" in texto.rsplit("OTRAS TABLAS", 1)[1]
    assert len(texto) < 10_000


def test_tablas_mencionadas():
    assert mencionadas("No existe ensembl_pseudogene_exons ni clima.", GRANDE) == {
        "ensembl_pseudogene_exons"}


def test_varias_consultas_con_titulo():
    texto = ("```sql\n-- Total de regiones\nSELECT count(*) FROM r\n```\n"
             "```sql\n-- Por cromosoma\nSELECT chromosome, count(*) FROM r GROUP BY 1\n```")
    assert extraer_partes(texto) == [
        ParteSQL("Total de regiones", "SELECT count(*) FROM r"),
        ParteSQL("Por cromosoma", "SELECT chromosome, count(*) FROM r GROUP BY 1")]
    assert extraer_partes("SELECT 1") == [ParteSQL(None, "SELECT 1")]


def test_mas_de_cinco_consultas_se_rechazan():
    with pytest.raises(PreguntaSinRespuesta, match="más de 5"):
        extraer_partes("\n".join("```sql\nSELECT 1\n```" for _ in range(6)))


def test_el_modelo_pide_tablas():
    with pytest.raises(FaltanTablas) as error:
        extraer_partes("NECESITO: pagos, `ventas`")
    assert error.value.nombres == ["pagos", "ventas"]


@pytest.fixture
def pocas(monkeypatch):
    """Con un máximo de 3 tablas, Pura Vida (11) ya se considera grande."""
    monkeypatch.setattr(service, "get_settings", lambda: SimpleNamespace(schema_max_tables=3))


@pytest.fixture
def modelo(monkeypatch):
    recibidos = []

    def preparar(*respuestas):
        pendientes = list(respuestas)

        def completar(mensajes):
            recibidos.append(mensajes[0]["content"])
            siguiente = pendientes.pop(0)
            return siguiente(recibidos[-1]) if callable(siguiente) else siguiente

        monkeypatch.setattr(sql_generator, "completar", completar)
        return recibidos

    return preparar


def otra_tabla(prompt):
    """La primera de las que no llegaron completas."""
    return prompt.rsplit("OTRAS TABLAS", 1)[1].split("\n")[1].split(",")[0].strip()


def test_reintenta_si_pide_una_tabla_que_existe(postgres, pocas, modelo):
    recibidos = modelo(lambda prompt: f"NECESITO: {otra_tabla(prompt)}",
                       lambda prompt: "SELECT 1 AS n")
    respuesta = service.responder("¿Cuántas sucursales hay?", postgres, lambda r: None)
    assert respuesta.resultado.filas == [[1]]
    pedida = otra_tabla(recibidos[0])
    assert f"TABLA {pedida}\n" not in recibidos[0]
    assert f"TABLA {pedida}\n" in recibidos[1]


def test_antes_de_decir_que_no_existe_revisa_el_catalogo(postgres, pocas, modelo):
    recibidos = modelo(
        lambda prompt: f"SIN_RESPUESTA: El esquema no contiene la tabla {otra_tabla(prompt)}.",
        "SELECT 1 AS n")
    respuesta = service.responder("¿Cuántas sucursales hay?", postgres, lambda r: None)
    assert respuesta.resultado.filas == [[1]]
    assert len(recibidos) == 2


def test_si_de_verdad_falta_lo_dice(postgres, pocas, modelo):
    modelo("SIN_RESPUESTA: No hay datos del clima.")
    with pytest.raises(PreguntaSinRespuesta, match="clima"):
        service.responder("¿Qué clima hizo?", postgres, lambda r: None)


def test_pide_una_tabla_que_no_existe(postgres, pocas, modelo):
    modelo("NECESITO: clima_diario")
    with pytest.raises(PreguntaSinRespuesta, match="clima_diario"):
        service.responder("¿Qué clima hizo?", postgres, lambda r: None)


DOS_PARTES = ("```sql\n-- Provincias\nSELECT count(*) AS provincias FROM provincias\n```\n"
              "```sql\n-- Categorías\nSELECT count(*) AS categorias FROM categorias\n```")


def test_pregunta_de_varias_partes(postgres, modelo):
    modelo(DOS_PARTES)
    registros = []
    respuesta = service.responder("¿Cuántas provincias y categorías hay?", postgres,
                                  registros.append)
    assert [p.titulo for p in respuesta.partes] == ["Provincias", "Categorías"]
    assert respuesta.partes[0].resultado.filas == [[7]]
    assert [(r.estado, r.pregunta) for r in registros] == [
        ("ejecutada", "¿Cuántas provincias y categorías hay? (parte 1 de 2: Provincias)"),
        ("ejecutada", "¿Cuántas provincias y categorías hay? (parte 2 de 2: Categorías)")]


def test_una_parte_peligrosa_frena_todas(postgres, modelo):
    modelo("```sql\n-- Total\nSELECT count(*) FROM provincias\n```\n"
           "```sql\n-- Borrar\nDELETE FROM provincias\n```")
    registros = []
    with pytest.raises(SQLNoPermitido):
        service.responder("¿Cuántas provincias?", postgres, registros.append)
    assert [r.estado for r in registros] == ["rechazada"]  # ninguna se ejecutó


def test_una_parte_que_falla_no_tapa_las_demas(postgres, modelo):
    modelo("```sql\n-- Bien\nSELECT count(*) AS n FROM provincias\n```\n"
           "```sql\n-- Mal\nSELECT columna_que_no_existe FROM provincias\n```",
           "SELECT otra_que_tampoco FROM provincias")
    respuesta = service.responder("¿Dos cosas?", postgres, lambda r: None)
    bien, mal = respuesta.partes
    assert bien.resultado.filas == [[7]] and bien.error is None
    assert mal.resultado is None and "rechazó" in mal.error


def test_la_api_devuelve_las_partes(engine, modelo):
    modelo(DOS_PARTES)
    app.dependency_overrides[get_auditor] = lambda: lambda registro: None
    app.dependency_overrides[get_reglas] = lambda: Reglas()
    try:
        cuerpo = client.post("/ask", json={"question": "¿Provincias y categorías?"}).json()
    finally:
        app.dependency_overrides.clear()
    assert [p["title"] for p in cuerpo["parts"]] == ["Provincias", "Categorías"]
    assert cuerpo["parts"][0]["result"]["rows"] == [[7]]
    assert cuerpo["parts"][1]["error"] is None


def test_mcp_pide_de_a_una(postgres, modelo):
    modelo(DOS_PARTES)
    with pytest.raises(PreguntaSinRespuesta, match="2 consultas"):
        service.generar_sin_ejecutar("¿Dos cosas?", postgres, lambda r: None)
