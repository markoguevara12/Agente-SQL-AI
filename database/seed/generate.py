"""Genera y carga los datos de Distribuidora Pura Vida.

Uso (desde backend/):
    uv run python ../database/seed/generate.py
    uv run python ../database/seed/generate.py --reset     # borra y vuelve a cargar
    uv run python ../database/seed/generate.py --motor oracle   # o mysql, o sqlserver

En los otros motores también crea las tablas y el usuario de solo lectura, y usa la misma
fecha final que la base de PostgreSQL: así los cuatro tienen exactamente los mismos datos.

Con la misma semilla, cantidad y fecha final, los datos son siempre los mismos.
Los montos se calculan en céntimos (enteros) para no arrastrar errores de redondeo.
"""

import argparse
import os
import random
import sys
import time
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import accumulate
from pathlib import Path

import psycopg
from dotenv import dotenv_values
from psycopg import sql

import catalogo as cat
import otros_motores

RAIZ = Path(__file__).resolve().parents[2]
DIAS_HISTORIA = 730
TAMANO_LOTE = 50_000

# Orden de carga: respeta las llaves foráneas
COLUMNAS = {
    "provincias": ["id", "nombre", "region"],
    "sucursales": ["id", "nombre", "provincia_id", "fecha_apertura"],
    "empleados": ["id", "nombre", "puesto", "sucursal_id", "jefe_id", "salario", "fecha_ingreso"],
    "clientes": ["id", "nombre", "tipo", "provincia_id", "fecha_registro"],
    "categorias": ["id", "nombre"],
    "proveedores": ["id", "nombre", "pais", "tiempo_entrega_dias"],
    "productos": ["id", "nombre", "categoria_id", "proveedor_id", "precio", "costo", "codigo"],
    "inventario": ["producto_id", "sucursal_id", "existencias", "minimo"],
    "ventas": ["id", "cliente_id", "empleado_id", "sucursal_id", "fecha", "estado", "total"],
    "detalle_venta": ["id", "venta_id", "producto_id", "cantidad", "precio_unitario", "descuento"],
    "pagos": ["id", "venta_id", "metodo", "monto", "fecha"],
}


def domingo_de_pascua(anio: int) -> date:
    """Algoritmo gregoriano anónimo."""
    a, b, c = anio % 19, anio // 100, anio % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    mes, dia = divmod(h + m - 7 * n + 114, 31)
    return date(anio, mes, dia + 1)


def es_temporada_alta(dia: date) -> bool:
    """Diciembre, y los diez días que terminan el Miércoles Santo."""
    pascua = domingo_de_pascua(dia.year)
    return dia.month == 12 or pascua - timedelta(days=13) <= dia <= pascua - timedelta(days=4)


def peso_del_dia(dia: date, inicio: date) -> float:
    peso = [1.0, 1.0, 1.0, 1.05, 1.25, 0.85, 0.30][dia.weekday()]
    peso *= {1: 0.85, 2: 0.92, 8: 1.08, 11: 1.12}.get(dia.month, 1.0)
    pascua = domingo_de_pascua(dia.year)
    if dia in (pascua - timedelta(days=3), pascua - timedelta(days=2)):
        peso *= 0.15  # Jueves y Viernes Santo
    elif es_temporada_alta(dia):
        peso *= 1.5
    if (dia.month, dia.day) in ((1, 1), (12, 25)):
        peso *= 0.1
    return peso * (1 + 0.10 * (dia - inicio).days / 365)  # crecimiento anual


def colones(centimos: int) -> str:
    return f"{centimos // 100}.{centimos % 100:02d}"


@dataclass
class Cliente:
    id: int
    provincia_id: int
    volumen: float
    peso: float
    registro: date
    ultima_compra: date


class Generador:
    def __init__(self, n_ventas: int, fecha_fin: date, semilla: int = 42, n_clientes: int = 3000):
        self.rnd = random.Random(semilla)
        self.n_ventas = n_ventas
        self.fin = fecha_fin
        self.inicio = fecha_fin - timedelta(days=DIAS_HISTORIA - 1)
        self.dimensiones: dict[str, list[tuple]] = {}
        self._provincias_y_sucursales()
        self._empleados()
        self._clientes(n_clientes)
        self._productos()
        self._inventario()

    # --- Tablas de referencia -------------------------------------------------

    def _provincias_y_sucursales(self) -> None:
        self.dimensiones["provincias"] = [
            (i, nombre, region) for i, (nombre, region, _, _) in enumerate(cat.PROVINCIAS, 1)
        ]
        id_provincia = {fila[1]: fila[0] for fila in self.dimensiones["provincias"]}
        self.dimensiones["sucursales"] = [
            (i, nombre, id_provincia[provincia], self.fin - timedelta(days=int(anios * 365)))
            for i, (nombre, provincia, anios) in enumerate(cat.SUCURSALES, 1)
        ]
        self.apertura = {fila[0]: fila[3] for fila in self.dimensiones["sucursales"]}
        self.sucursales_de: dict[int, list[int]] = {}
        for sucursal_id, _, provincia_id, _ in self.dimensiones["sucursales"]:
            self.sucursales_de.setdefault(provincia_id, []).append(sucursal_id)

    def _persona(self) -> str:
        r = self.rnd
        return f"{r.choice(cat.NOMBRES)} {r.choice(cat.APELLIDOS)} {r.choice(cat.APELLIDOS)}"

    def _empleados(self) -> None:
        r = self.rnd
        filas: list[tuple] = []
        # sucursal -> [(empleado, fecha de ingreso, factor de ticket, peso de ventas)]
        self.vendedores: dict[int, list[tuple[int, date, float, float]]] = {}

        def agregar(puesto, sucursal_id, jefe_id, salario_min, salario_max, ingreso):
            salario = r.randrange(salario_min, salario_max, 5000)
            filas.append((len(filas) + 1, self._persona(), puesto, sucursal_id, jefe_id,
                          f"{salario}.00", ingreso))
            return len(filas)

        gerente_general = agregar("Gerente general", 1, None, 3_200_000, 3_800_000, self.apertura[1])
        for sucursal_id, apertura in self.apertura.items():
            gerente = agregar("Gerente de sucursal", sucursal_id, gerente_general,
                              1_300_000, 1_900_000, apertura)
            supervisor = agregar("Supervisor de ventas", sucursal_id, gerente,
                                 800_000, 1_100_000, apertura)
            dias_abierta = (self.fin - apertura).days
            for n in range(r.randint(5, 8)):
                # Los dos primeros están desde la apertura: siempre hay quien venda
                ingreso = apertura if n < 2 else apertura + timedelta(days=r.randrange(dias_abierta))
                vendedor = agregar("Vendedor", sucursal_id, supervisor, 420_000, 680_000, ingreso)
                self.vendedores.setdefault(sucursal_id, []).append(
                    (vendedor, ingreso, r.uniform(0.75, 1.4), r.uniform(0.5, 1.5)))
            for puesto, cuantos in (("Bodeguero", 2), ("Cajero", 1)):
                for _ in range(cuantos):
                    agregar(puesto, sucursal_id, gerente, 390_000, 520_000,
                            apertura + timedelta(days=r.randrange(dias_abierta)))
        self.dimensiones["empleados"] = filas

    def _clientes(self, cantidad: int) -> None:
        r = self.rnd
        filas, self.clientes = [], []
        pesos_tipo = [t[1] for t in cat.TIPOS_CLIENTE]
        pesos_provincia = [p[2] for p in cat.PROVINCIAS]
        for cliente_id in range(1, cantidad + 1):
            tipo, _, volumen, prefijos = r.choices(cat.TIPOS_CLIENTE, pesos_tipo)[0]
            provincia_id = r.choices(range(1, len(cat.PROVINCIAS) + 1), pesos_provincia)[0]
            # 70 % ya era cliente antes del período; el resto llega durante los dos años
            if r.random() < 0.70:
                registro = self.inicio - timedelta(days=r.randrange(1, 2500))
            else:
                registro = self.inicio + timedelta(days=r.randrange(DIAS_HISTORIA - 5))
            # 8 % dejó de comprar hace más de 90 días
            ultima = self.fin
            if r.random() < 0.08:
                ultima = max(registro, self.fin - timedelta(days=r.randrange(95, 400)))
            nombre = f"{r.choice(prefijos)} {r.choice(cat.NOMBRES_COMERCIO)}"
            if r.random() < 0.5:
                nombre += f" de {r.choice(cat.APELLIDOS)}"
            filas.append((cliente_id, nombre, tipo, provincia_id, registro))
            # Pareto: pocos clientes concentran buena parte de las compras
            peso = min(r.paretovariate(1.16), 40)
            self.clientes.append(Cliente(cliente_id, provincia_id, volumen, peso, registro, ultima))
        self.dimensiones["clientes"] = filas

    def _productos(self) -> None:
        r = self.rnd
        self.dimensiones["categorias"] = [(i, nombre) for i, nombre in enumerate(cat.CATALOGO, 1)]
        self.dimensiones["proveedores"] = [(i, *p) for i, p in enumerate(cat.PROVEEDORES, 1)]
        filas, self.precio, self.peso_normal, self.peso_alta = [], [], [], []
        for categoria_id, (categoria, (marcas, tipos)) in enumerate(cat.CATALOGO.items(), 1):
            for tipo, presentaciones in tipos:
                for marca in marcas:
                    proveedor_id = r.randint(1, len(cat.PROVEEDORES))
                    for presentacion, precio_base in presentaciones:
                        precio = round(precio_base * r.uniform(0.9, 1.15) / 5) * 5
                        costo = round(precio * r.uniform(0.62, 0.86))
                        producto_id = len(filas) + 1
                        filas.append((producto_id, f"{tipo} {marca} {presentacion}",
                                      categoria_id, proveedor_id, f"{precio}.00", f"{costo}.00",
                                      f"{categoria[:3].upper()}-{producto_id:04d}"))
                        peso = min(r.paretovariate(1.1), 30)  # productos estrella
                        self.precio.append(precio)
                        self.peso_normal.append(peso)
                        self.peso_alta.append(peso * (1.7 if categoria == "Bebidas" else 1))
        self.dimensiones["productos"] = filas

    def _inventario(self) -> None:
        r = self.rnd
        corte_estrella = sorted(self.peso_normal, reverse=True)[len(self.peso_normal) // 10]
        filas = []
        for producto_id, peso in enumerate(self.peso_normal, 1):
            for sucursal_id in self.apertura:
                minimo = max(10, round(12 * peso / 5) * 5)
                azar = r.random()
                # Los productos estrella se agotan más
                faltante = 0.22 if peso >= corte_estrella else 0.06
                if azar < faltante * 0.2:
                    existencias = 0
                elif azar < faltante:
                    existencias = r.randrange(1, minimo)
                else:
                    existencias = round(minimo * r.uniform(1.0, 6.0))
                filas.append((producto_id, sucursal_id, existencias, minimo))
        self.dimensiones["inventario"] = filas

    # --- Ventas ---------------------------------------------------------------

    def lotes_ventas(self) -> Iterator[dict[str, list[tuple]]]:
        """Entrega lotes de ventas, detalle_venta y pagos, en orden cronológico."""
        r = self.rnd
        dias = [self.inicio + timedelta(days=i) for i in range(DIAS_HISTORIA)]
        por_dia = Counter(r.choices(dias, [peso_del_dia(d, self.inicio) for d in dias],
                                    k=self.n_ventas))
        ids_producto = range(1, len(self.precio) + 1)
        acum_normal = list(accumulate(self.peso_normal))
        acum_alta = list(accumulate(self.peso_alta))
        lote = {"ventas": [], "detalle_venta": [], "pagos": []}
        venta_id = detalle_id = pago_id = 0

        for dia in dias:
            cantidad_ventas = por_dia[dia]
            if not cantidad_ventas:
                continue
            activos = [c for c in self.clientes if c.registro <= dia <= c.ultima_compra]
            compradores = r.choices(activos, [c.peso for c in activos], k=cantidad_ventas)
            horas = sorted(r.randrange(7 * 3600, 18 * 3600) for _ in range(cantidad_ventas))
            alta = es_temporada_alta(dia)
            acumulado = acum_alta if alta else acum_normal
            # Los precios suben 4 % cada enero
            ajuste = 0.96 ** (self.fin.year - dia.year)
            medianoche = datetime(dia.year, dia.month, dia.day)

            for cliente, segundos in zip(compradores, horas):
                venta_id += 1
                fecha = medianoche + timedelta(seconds=segundos)
                sucursal_id = self._sucursal_para(cliente, dia)
                vendedor_id, _, ticket, _ = self._vendedor_para(sucursal_id, dia)

                n_lineas = r.choices((1, 2, 3, 4, 5, 6), (25, 27, 22, 14, 8, 4))[0]
                productos = dict.fromkeys(
                    r.choices(ids_producto, cum_weights=acumulado, k=n_lineas))
                total = 0
                for producto_id in productos:
                    detalle_id += 1
                    base = r.choice((2, 3, 4, 6, 6, 12, 12, 24))
                    cantidad = max(1, round(base * cliente.volumen * ticket))
                    precio = round(self.precio[producto_id - 1] * ajuste / 5) * 5
                    descuento = r.choices((0, 5, 10, 15), (75, 13, 9, 3))[0]
                    total += cantidad * precio * (100 - descuento)  # exacto, en céntimos
                    lote["detalle_venta"].append(
                        (detalle_id, venta_id, producto_id, cantidad, precio, descuento))

                estado, pagos = self._pagos(cliente, fecha, total)
                for metodo, monto, fecha_pago in pagos:
                    pago_id += 1
                    lote["pagos"].append((pago_id, venta_id, metodo, colones(monto), fecha_pago))
                lote["ventas"].append((venta_id, cliente.id, vendedor_id, sucursal_id, fecha,
                                       estado, colones(total)))
                if len(lote["ventas"]) >= TAMANO_LOTE:
                    yield lote
                    lote = {"ventas": [], "detalle_venta": [], "pagos": []}
        if lote["ventas"]:
            yield lote

    def _sucursal_para(self, cliente: Cliente, dia: date) -> int:
        """Casi siempre una sucursal de la provincia del cliente que ya esté abierta."""
        if self.rnd.random() < 0.94:
            cercanas = [s for s in self.sucursales_de[cliente.provincia_id]
                        if self.apertura[s] <= dia]
            if cercanas:
                return cercanas[cliente.id % len(cercanas)]
        return self.rnd.choice([s for s, apertura in self.apertura.items() if apertura <= dia])

    def _vendedor_para(self, sucursal_id: int, dia: date) -> tuple[int, date, float, float]:
        contratados = [v for v in self.vendedores[sucursal_id] if v[1] <= dia]
        return self.rnd.choices(contratados, [v[3] for v in contratados])[0]

    def _pagos(self, cliente: Cliente, fecha: datetime, total: int):
        """Devuelve el estado de la venta y sus pagos (método, céntimos, fecha)."""
        r = self.rnd
        if r.random() < 0.03:
            return "anulada", []
        # SINPE crece durante el período y varía por provincia
        avance = (fecha.date() - self.inicio).days / DIAS_HISTORIA
        sinpe = (18 + 20 * avance) * cat.PROVINCIAS[cliente.provincia_id - 1][3]
        metodo = r.choices(("efectivo", "tarjeta", "sinpe", "credito"), (30, 27, sinpe, 18))[0]
        if metodo != "credito":
            if r.random() < 0.04:  # paga una parte con otro método
                parte = total * r.randint(30, 70) // 100
                otro = "efectivo" if metodo != "efectivo" else "sinpe"
                return "completada", [(metodo, parte, fecha), (otro, total - parte, fecha)]
            return "completada", [(metodo, total, fecha)]
        # A crédito: uno o dos abonos en los siguientes 45 días
        if r.random() < 0.3:
            parte = total // 2
            abonos = [(parte, r.randint(5, 20)), (total - parte, r.randint(21, 45))]
        else:
            abonos = [(total, r.randint(8, 45))]
        pagos = [("credito", monto, fecha + timedelta(days=dias)) for monto, dias in abonos]
        realizados = [p for p in pagos if p[2].date() <= self.fin]
        return ("completada" if len(realizados) == len(pagos) else "pendiente"), realizados


# --- Carga ----------------------------------------------------------------------


def copiar(cur: psycopg.Cursor, tabla: str, filas: list[tuple]) -> None:
    consulta = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(tabla), sql.SQL(", ").join(map(sql.Identifier, COLUMNAS[tabla])))
    with cur.copy(consulta) as copia:
        for fila in filas:
            copia.write_row(fila)


def cargar(conexion: psycopg.Connection, generador: Generador, reset: bool) -> None:
    """Carga todo en una transacción: si algo falla, la base queda como estaba."""
    with conexion.transaction(), conexion.cursor() as cur:
        tablas = sql.SQL(", ").join(map(sql.Identifier, COLUMNAS))
        if reset:
            cur.execute(sql.SQL("TRUNCATE {} RESTART IDENTITY").format(tablas))
        elif cur.execute("SELECT EXISTS (SELECT 1 FROM provincias)").fetchone()[0]:
            sys.exit("La base ya tiene datos. Usá --reset para borrarlos y volver a cargar.")

        for tabla, filas in generador.dimensiones.items():
            copiar(cur, tabla, filas)
        cargadas = 0
        for lote in generador.lotes_ventas():
            for tabla, filas in lote.items():
                copiar(cur, tabla, filas)
            cargadas += len(lote["ventas"])
            print(f"  ventas: {cargadas:,} / {generador.n_ventas:,}", flush=True)

        # Los ids se insertaron a mano: hay que adelantar las secuencias
        for tabla, columnas in COLUMNAS.items():
            if "id" in columnas:
                cur.execute(sql.SQL(
                    "SELECT setval(pg_get_serial_sequence({}, 'id'), max(id)) FROM {}"
                ).format(sql.Literal(tabla), sql.Identifier(tabla)))
        cur.execute(sql.SQL("ANALYZE {}").format(tablas))


def conectar_postgres(env: dict[str, str | None]) -> psycopg.Connection:
    return psycopg.connect(
        host=env["POSTGRES_HOST"], port=env["POSTGRES_PORT"], dbname=env["POSTGRES_DB"],
        user=env["POSTGRES_USER"], password=env["POSTGRES_PASSWORD"], connect_timeout=5)


def ultima_venta(env: dict[str, str | None]) -> date:
    with conectar_postgres(env) as conexion:
        fecha = conexion.execute("SELECT max(fecha)::date FROM ventas").fetchone()[0]
    return fecha or sys.exit("PostgreSQL no tiene datos: cargalo primero o usá --fecha-fin.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Carga los datos de Distribuidora Pura Vida")
    parser.add_argument("--ventas", type=int, default=500_000)
    parser.add_argument("--semilla", type=int, default=42)
    parser.add_argument("--fecha-fin", type=date.fromisoformat,
                        help="último día con ventas, AAAA-MM-DD (por defecto, ayer; en los "
                             "otros motores, el mismo que tiene PostgreSQL)")
    parser.add_argument("--motor", choices=["postgresql", *otros_motores.MOTORES],
                        default="postgresql")
    parser.add_argument("--reset", action="store_true", help="borra los datos actuales")
    args = parser.parse_args()

    # Las variables del entorno ganan: así se carga otra base (Neon) sin tocar el .env
    env = dotenv_values(RAIZ / ".env") | {
        k: v for k, v in os.environ.items() if k.startswith("POSTGRES_")}
    if not env:
        sys.exit("Falta el archivo .env (copialo de .env.example).")
    comienzo = time.perf_counter()
    if args.motor == "postgresql":
        fecha_fin = args.fecha_fin or date.today() - timedelta(days=1)
    else:
        fecha_fin = args.fecha_fin or ultima_venta(env)
    generador = Generador(args.ventas, fecha_fin, args.semilla)
    print(f"Generando {args.ventas:,} ventas del {generador.inicio} al {generador.fin}")
    if args.motor == "postgresql":
        with conectar_postgres(env) as conexion:
            cargar(conexion, generador, args.reset)
    else:
        otros_motores.cargar(args.motor, env, generador, COLUMNAS, args.reset)
    print(f"Listo en {time.perf_counter() - comienzo:.0f} s")


if __name__ == "__main__":
    main()
