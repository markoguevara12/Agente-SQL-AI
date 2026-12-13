"""Servidor MCP, con un cliente MCP real contra la base de Docker y el modelo simulado."""

import sys
from dataclasses import replace
from pathlib import Path

import anyio
import pytest
from conftest import abrir_perfil
from mcp.client.client import Client
from mcp.client.stdio import StdioServerParameters, stdio_client
from sqlalchemy import create_engine, text

from app.agent import sql_generator
from app.agent.llm import LimiteIA
from app.db.bases import listar_perfiles
from app.db.engine import get_app_engine
from app.db.reglas import Reglas
from mcp_server import server

RAIZ = Path(__file__).resolve().parents[2]
PROTOCOLOS = ["legacy", "auto"]


@pytest.fixture
def registros(postgres, monkeypatch):
    """Reemplaza la auditoría por una lista de (origen, base, registro)."""
    guardados = []
    monkeypatch.setattr(server, "crear_auditor", lambda _, base, origen: (
        lambda registro: guardados.append((origen, base, registro))))
    monkeypatch.setattr(server.reglas, "leer", lambda conn, base: Reglas())
    return guardados


@pytest.fixture
def modelo(monkeypatch):
    def preparar(respuesta):
        def completar(mensajes):
            if isinstance(respuesta, Exception):
                raise respuesta
            return respuesta

        monkeypatch.setattr(sql_generator, "completar", completar)

    preparar(AssertionError("esta herramienta no debe llamar a la IA"))
    return preparar


@pytest.fixture
def perfiles(postgres, monkeypatch):
    """Cambia los perfiles que ve el servidor, sin tocar los guardados."""
    reales = listar_perfiles(get_app_engine())

    def cambiar(**cambios):
        monkeypatch.setattr(server, "listar_perfiles", lambda _: [
            replace(p, **cambios) if p.nombre == "postgresql" else p for p in reales])

    return cambiar


def con_cliente(accion, destino=server.servidor, modo="auto"):
    async def correr():
        async with Client(destino, mode=modo) as cliente:
            return await accion(cliente)

    return anyio.run(correr)


def llamar(herramienta, **argumentos):
    return con_cliente(lambda c: c.call_tool(herramienta, argumentos))


def error_de(respuesta):
    assert respuesta.is_error
    return respuesta.content[0].text


# --- Herramientas -----------------------------------------------------------------------


def test_solo_hay_herramientas_de_lectura():
    herramientas = con_cliente(lambda c: c.list_tools()).tools
    assert {h.name for h in herramientas} == {
        "listar_bases", "ver_esquema", "generar_sql", "ejecutar_consulta"}
    for h in herramientas:
        assert h.annotations.read_only_hint is True, h.name
        assert h.annotations.destructive_hint is False, h.name


def test_ver_esquema(registros):
    texto = llamar("ver_esquema", base="postgresql").structured_content["result"]
    assert "TABLA ventas" in texto and "FOREIGN KEY" in texto
    assert "San José" not in texto  # solo estructura


def test_ejecuta_y_audita_con_su_origen(registros, modelo):
    respuesta = llamar("ejecutar_consulta", base="postgresql", pregunta="¿Cuántas provincias?",
                       sql="SELECT count(*) AS n FROM provincias")
    datos = respuesta.structured_content
    assert (datos["columnas"], datos["filas"], datos["truncado"]) == (["n"], [[7]], False)
    [(origen, base, registro)] = registros
    assert (origen, base, registro.modo, registro.estado, registro.filas) == (
        "mcp", "postgresql", "consulta", "ejecutada", 1)
    assert "¿Cuántas provincias?" in registro.pregunta


@pytest.mark.parametrize("sql", [
    "DELETE FROM pagos",
    "DROP TABLE pagos",
    "SELECT 1; DROP TABLE pagos",
    "SELECT 1 /* inocente */; /* */ TRUNCATE pagos",
    "WITH x AS (DELETE FROM pagos RETURNING *) SELECT * FROM x",
    "CREATE INDEX i ON ventas (fecha)",
    "SELECT * FROM pg_shadow",
    "SELECT pg_sleep(60)",
])
def test_rechaza_y_audita_lo_que_no_es_lectura(registros, sql):
    error_de(llamar("ejecutar_consulta", base="postgresql", sql=sql))
    [(origen, _, registro)] = registros
    assert (origen, registro.estado, registro.sql) == ("mcp", "rechazada", sql)


def test_el_sql_dentro_de_un_texto_es_un_dato(registros):
    respuesta = llamar("ejecutar_consulta", base="postgresql",
                       sql="SELECT '; DROP TABLE pagos; --' AS texto")
    assert respuesta.structured_content["filas"] == [["; DROP TABLE pagos; --"]]


@pytest.mark.parametrize("del_perfil, esperadas", [(None, 200), (10_000, 200), (50, 50)])
def test_tope_de_filas(registros, perfiles, del_perfil, esperadas):
    perfiles(max_filas=del_perfil)
    datos = llamar("ejecutar_consulta", base="postgresql",
                   sql="SELECT id FROM ventas").structured_content
    assert (len(datos["filas"]), datos["truncado"]) == (esperadas, True)


# --- Generar SQL ------------------------------------------------------------------------


def test_generar_no_ejecuta(registros, modelo, monkeypatch):
    def no_ejecutar(*_):
        raise AssertionError("generar_sql no debe ejecutar")

    monkeypatch.setattr("app.agent.service.ejecutar_consulta", no_ejecutar)
    modelo("```sql\nSELECT count(*) AS n FROM provincias\n```")
    datos = llamar("generar_sql", base="postgresql", pregunta="¿Cuántas provincias hay?")
    assert "provincias" in datos.structured_content["sql"]
    [(origen, _, registro)] = registros
    assert (origen, registro.estado, registro.filas) == ("mcp", "propuesta", None)
    assert registro.sql == datos.structured_content["sql"]


@pytest.mark.parametrize("respuesta, estado, mensaje", [
    ("DROP TABLE pagos", "rechazada", "SELECT"),
    ("SIN_RESPUESTA: no hay datos del clima", "rechazada", "clima"),
    ('REGLA: {"tipo": "stock_minimo", "valor": 20}', "rechazada", "desde la web"),
    (LimiteIA("Se alcanzó el límite"), "error", "Se alcanzó el límite"),
])
def test_generar_explica_por_que_no_hay_sql(registros, modelo, respuesta, estado, mensaje):
    modelo(respuesta)
    assert mensaje in error_de(llamar("generar_sql", base="postgresql", pregunta="una pregunta"))
    [(origen, _, registro)] = registros
    assert (origen, registro.estado) == ("mcp", estado)


# --- Qué bases se ven -------------------------------------------------------------------


def test_lista_las_bases_de_prueba_sin_datos_de_conexion(postgres):
    respuesta = llamar("listar_bases")
    bases = respuesta.structured_content["result"]
    assert [b["nombre"] for b in bases] == ["postgresql", "oracle", "mysql", "sqlserver"]
    for reservado in ("agente_lectura", "127.0.0.1", "PASSWORD"):
        assert reservado not in respuesta.content[0].text


def test_un_perfil_sin_habilitar_no_existe_para_mcp(registros, modelo, perfiles):
    perfiles(mcp=False)
    nombres = [b["nombre"] for b in llamar("listar_bases").structured_content["result"]]
    assert "postgresql" not in nombres
    for herramienta, extra in (("ver_esquema", {}), ("generar_sql", {"pregunta": "¿Cuántas?"}),
                               ("ejecutar_consulta", {"sql": "SELECT 1"})):
        apagada = error_de(llamar(herramienta, base="postgresql", **extra))
        assert "no está disponible por MCP" in apagada
        assert apagada == error_de(llamar(herramienta, base="inventada", **extra))
    assert registros == []


def test_un_perfil_nuevo_queda_apagado(postgres):
    with get_app_engine().connect() as conn:
        assert conn.execute(text(
            "SELECT column_default, is_nullable FROM information_schema.columns "
            "WHERE table_name = 'perfiles' AND column_name = 'mcp'")).one() == ("false", "NO")


# --- Errores ----------------------------------------------------------------------------


def test_sin_conexion_no_filtra_detalles(monkeypatch):
    caida = create_engine("postgresql+psycopg://usuario_x:clave_x@127.0.0.1:1/nada",
                          connect_args={"connect_timeout": 2})
    monkeypatch.setattr(server, "get_app_engine", lambda: caida)
    mensaje = error_de(llamar("listar_bases"))
    assert "No hay conexión" in mensaje
    assert "usuario_x" not in mensaje and "127.0.0.1" not in mensaje


def test_un_error_que_cita_datos_no_se_muestra(registros):
    mensaje = error_de(llamar("ejecutar_consulta", base="postgresql",
                              sql="SELECT nombre::int FROM provincias"))
    assert "no pudo completar" in mensaje and "San José" not in mensaje


# --- El proceso de verdad, como lo levanta Claude ---------------------------------------


@pytest.mark.parametrize("modo", PROTOCOLOS)
def test_arranca_por_stdio(postgres, tmp_path, modo):
    proceso = stdio_client(StdioServerParameters(
        command=sys.executable, args=[str(RAIZ / "mcp_server" / "server.py")], cwd=tmp_path))

    async def esquema(cliente):
        return await cliente.call_tool("ver_esquema", {"base": "postgresql"})

    assert "TABLA ventas" in con_cliente(esquema, proceso, modo).structured_content["result"]


@pytest.mark.parametrize("nombre", ["oracle", "mysql", "sqlserver"])
def test_los_otros_motores(registros, nombre):
    abrir_perfil(nombre)
    datos = llamar("ejecutar_consulta", base=nombre,
                   sql="SELECT id FROM ventas").structured_content
    assert (len(datos["filas"]), datos["truncado"]) == (200, True)
