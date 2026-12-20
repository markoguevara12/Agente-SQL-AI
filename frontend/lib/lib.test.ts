import assert from "node:assert/strict";
import { test } from "node:test";

import { buildCharts, chartData, measureOptions } from "./chart.ts";
import { toCsv } from "./csv.ts";
import { formatCell, formatCompact, formatPeriod } from "./format.ts";
import { statusTone } from "./status.ts";
import { layoutColumns, tableWidth } from "./table-layout.ts";
import type { Cell, ColumnFormat } from "./types.ts";

type Options = { additive?: boolean; complete?: boolean };

/** Cada columna se describe como «nombre:formato». */
function data(columns: string[], rows: Cell[][], { additive = true, complete = true }: Options = {}) {
  const names = columns.map((column) => column.split(":")[0]);
  const formats = columns.map((column) => (column.split(":")[1] ?? "text") as ColumnFormat);
  return {
    columns: names,
    titles: names,
    rows,
    formats,
    additive: formats.map((format) => additive && (format === "money" || format === "integer")),
    complete,
  };
}
const kinds = (result: ReturnType<typeof data>) =>
  buildCharts(result, measureOptions(result)[0]?.columns ?? []).map((chart) => chart.kind);
const many = (count: number, name = "c") =>
  Array.from({ length: count }, (_, i): Cell[] => [`${name}${i}`, i + 1]);

test("fechas: área con una medida, líneas con varias, en orden cronológico", () => {
  const one = data(["mes", "total:money"], [["2026-02", 5], ["2026-01", 3]]);
  assert.deepEqual(kinds(one), ["area", "columns"]);
  assert.deepEqual(buildCharts(one, [1])[0].points, [
    { label: "2026-01", s0: 3 },
    { label: "2026-02", s0: 5 },
  ]);
  const two = data(["mes", "ventas:money", "costo:money"], [["2026-01", 3, 1], ["2026-02", 5, 2]]);
  assert.deepEqual(kinds(two), ["line", "columns"]);
  assert.equal(kinds(data(["anio:label", "n:integer"], [[2025, 1], [2026, 2]]))[0], "area");
});

test("mes y provincia son varias líneas, o barras apiladas", () => {
  const rows = [["2026-01", "Limón", 1], ["2026-01", "Heredia", 2], ["2026-02", "Limón", 3]];
  const result = data(["mes", "provincia", "total:integer"], rows);
  assert.deepEqual(kinds(result), ["line", "columns", "stacked"]);
  const [chart] = buildCharts(result, [2]);
  assert.deepEqual(chart.series, ["Heredia", "Limón"]);
  assert.deepEqual(chart.points[0], { label: "2026-01", s1: 1, s0: 2 });
});

test("dona solo si las categorías son las partes de un total", () => {
  const columns = ["provincia", "ventas:money"];
  const donut = (rows: Cell[][], options?: Options) =>
    kinds(data(columns, rows, options)).includes("donut");
  assert.equal(kinds(data(columns, many(6)))[0], "donut");
  assert.equal(donut(many(7)), false);
  assert.equal(donut([["A", 5], ["B", -1]]), false);
  assert.equal(donut(many(5), { complete: false }), false); // un «top 5»
  assert.equal(donut(many(5), { additive: false }), false); // promedios
  assert.equal(kinds(data(["provincia", "margen:percent"], many(3)))[0], "bars");
});

test("barras de mayor a menor, con los vacíos al final", () => {
  const result = data(["sucursal", "vendedor", "n:integer"], [["A", "X", 1], ["B", "Y", null], ["C", "Z", 2]]);
  const [chart] = buildCharts(result, [2]);
  assert.equal(chart.kind, "bars");
  assert.deepEqual(chart.points.map((p) => p.label), ["C · Z", "A · X", "B · Y"]);
});

test("varias medidas van juntas solo si comparten unidad, y no se apilan", () => {
  const columns = ["producto", "precio:money", "costo:money", "unidades:integer"];
  const result = data(columns, [["A", 10, 5, 3], ["B", 20, 8, 1]]);
  assert.deepEqual(measureOptions(result).map((option) => option.columns), [[1, 2], [1], [2], [3]]);
  assert.deepEqual(kinds(result), ["bars", "columns"]);
});

test("no grafica lo que se lee mejor en la tabla", () => {
  assert.deepEqual(kinds(data(["total:integer"], [[7]])), []);
  assert.deepEqual(kinds(data(["cliente", "n:integer"], many(31))), []);
  assert.deepEqual(kinds(data(["producto", "n:integer"], [["A", 1], ["A", 2]])), []);
  const invoices = [[1, "2026-10-01", 5], [2, "2026-10-02", 6]];
  assert.deepEqual(kinds(data(["id:label", "fecha", "total:money"], invoices)), []);
  const sales = ["fecha", "cliente", "vendedor", "sucursal", "estado", "total:money"];
  const rows = [["2026-10-01", "A", "B", "C", "x", 5], ["2026-10-02", "D", "E", "F", "x", 6]];
  assert.deepEqual(kinds(data(sales, rows)), []);
  assert.deepEqual(kinds(data(["id:label", "nombre"], [[1, "A"], [2, "B"]])), []);
});

test("la tabla mide su ancho: los textos se parten y las cifras, fechas y estados no", () => {
  const columns = ["fecha", "cliente", "estado", "total:money"];
  const rows = [["2026-12-11T17:59:54", "Súper Santa Elena de Barrantes", "completada", 34505]];
  const result = { ...data(columns, rows), currency: "₡" };
  const [date, client, state, total] = layoutColumns(result);
  assert.deepEqual([date, client, state, total].map((c) => c.wraps), [false, true, false, false]);
  assert.ok(client.minWidth < client.fullWidth / 2);
  assert.equal(client.breaksWords, false);
  assert.ok(tableWidth(result) > 430); // no entra al lado del gráfico
  const short = { ...data(["categoria", "ventas:money"], [["Limpieza", 5298953743.5]]), currency: "₡" };
  assert.ok(tableWidth(short) < 430);
});

test("estados", () => {
  const tones = ["Pagada", "pendiente", "ANULADA", "inactivo", "Activo", "xyz"].map(statusTone);
  assert.deepEqual(tones, ["good", "wait", "bad", "bad", "good", "neutral"]);
});

test("CSV: comillas, decimales, tildes y fórmulas", () => {
  const csv = toCsv(["nombre", "monto"], [['Súper; "El Roble"', 1234.5], ["=1+1", -3], [null, 0]]);
  assert.equal(csv, '\uFEFFnombre;monto\r\n"Súper; ""El Roble""";1234,5\r\n\'=1+1;-3\r\n;0');
});

test("formatos", () => {
  assert.equal(formatCell("2026-12-01T00:00:00"), "2026-12-01");
  assert.equal(formatCell("2026-12-01T08:30:00"), "2026-12-01 08:30:00");
  assert.equal(formatCell(2026, "label"), "2026");
  const plain = (text: string) => text.replaceAll("\u00a0", " ");
  // Los mismos casos que backend/tests/test_presentation.py
  assert.equal(plain(formatCell(28.9, "percent")), "28,90 %");
  assert.equal(plain(formatCell(1250300, "money", "₡")), "₡1 250 300,00");
  assert.equal(plain(formatCell(-5.5, "money", "₡")), "-₡5,50");
  assert.equal(plain(formatCell(1250, "money")), "1 250,00");
  assert.equal(plain(formatCell(1250, "integer")), "1 250");
  assert.equal(formatCell(2.5, "decimal"), "2,5");
  assert.equal(plain(formatCompact(1_200_000, "money", "₡")), "₡1,2 M");
  assert.equal(formatPeriod("2026-09"), "set 2026");
  assert.equal(formatPeriod("2026-09-05T00:00:00"), "5 set 2026");
  assert.equal(formatPeriod("2026"), "2026");
});

test("muchas categorías: el gráfico usa las filas que agrupó la base, con «Otros» al final", () => {
  // 500 filas cortadas por el tope: sin el gráfico de la base no se grafica nada
  const cut = { ...data(["region", "total:integer"], many(500)), complete: false };
  assert.deepEqual(kinds(cut), []);
  // La base mandó las 15 más grandes y el resto sumado en «Otros», que pesa más que cada una
  const grouped = [...many(15).reverse(), ["Otros", 9000] as Cell[]];
  const chart = { columns: ["region", "total"], rows: grouped, others: true };
  const [spec] = buildCharts(chartData({ ...cut, chart }), [1]);
  assert.equal(spec.kind, "bars");
  assert.equal(spec.points.length, 16);
  assert.equal(spec.points[0].label, "c14");
  // Ni suma ni agrupa en el navegador: los valores son los de la base
  assert.deepEqual(spec.points.at(-1), { label: "Otros", s0: 9000 });
});

test("sin gráfico de la base, se grafican las filas del resultado", () => {
  const result = data(["region", "total:integer"], many(5));
  assert.equal(chartData({ ...result, chart: null }).rows, result.rows);
});
