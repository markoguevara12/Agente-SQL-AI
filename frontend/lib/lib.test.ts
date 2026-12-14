import assert from "node:assert/strict";
import { test } from "node:test";

import { buildChart, measureColumns } from "./chart.ts";
import { toCsv } from "./csv.ts";
import { formatCell, formatCompact, formatPeriod } from "./format.ts";

test("una serie por mes es una línea en orden cronológico", () => {
  const chart = buildChart(["mes", "total"], [["2026-02", 5], ["2026-01", 3]], 1);
  assert.equal(chart?.kind, "line");
  assert.deepEqual(chart?.points, [{ label: "2026-01", s0: 3 }, { label: "2026-02", s0: 5 }]);
});

test("mes y provincia son varias líneas", () => {
  const rows = [["2026-01", "Limón", 1], ["2026-01", "Heredia", 2], ["2026-02", "Limón", 3]];
  const chart = buildChart(["mes", "provincia", "total"], rows, 2);
  assert.deepEqual(chart?.series, ["Heredia", "Limón"]);
  assert.deepEqual(chart?.points[0], { label: "2026-01", s1: 1, s0: 2 });
});

test("categorías son barras en el orden del resultado", () => {
  const chart = buildChart(["sucursal", "vendedor", "ticket"], [["A", "X", 1], ["B", "Y", 2]], 2);
  assert.equal(chart?.kind, "bar");
  assert.deepEqual(chart?.points.map((p) => p.label), ["A · X", "B · Y"]);
});

test("no grafica lo que se lee mejor en la tabla", () => {
  assert.equal(buildChart(["total"], [[7]], 0), null);
  const many = Array.from({ length: 31 }, (_, i) => [`c${i}`, i]);
  assert.equal(buildChart(["cliente", "n"], many, 1), null);
  assert.equal(buildChart(["producto", "n"], [["A", 1], ["A", 2]], 1), null);
  const provinces = Array.from({ length: 9 }, (_, i) => ["2026-01", `p${i}`, i]);
  assert.notEqual(buildChart(["mes", "p", "n"], provinces, 2)?.kind, "line");
});

test("ids y años no son medidas", () => {
  assert.deepEqual(measureColumns(["id", "anio", "cliente_id", "total"], [[1, 2026, 3, 4]]), [3]);
  assert.equal(buildChart(["anio", "total"], [[2025, 1], [2026, 2]], 1)?.kind, "line");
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
