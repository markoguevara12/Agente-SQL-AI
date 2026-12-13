import assert from "node:assert/strict";
import { test } from "node:test";
import { describeExecution, describeImpact } from "./admin.ts";
import type { Proposal } from "./types.ts";

const base: Proposal = {
  id: "1", request: "", sql: "", kind: "datos", tables: [], cascades_to: [], explanation: null,
  risk: null, confirmation: null, affected_rows: 1, affected_exact: true, table_rows: 30,
};

test("distingue conteo exacto, estimación y tabla completa", () => {
  assert.equal(describeImpact(base), "1 fila de 30");
  assert.equal(describeImpact({ ...base, affected_rows: 30 }), "30 filas, la tabla completa");
  assert.match(describeImpact({ ...base, affected_rows: 12, affected_exact: false }), /^Cerca de 12/);
  assert.match(describeImpact({ ...base, affected_rows: 0 }), /^Ninguna/);
});

test("crear un índice no dice que cambia filas", () => {
  const index = { ...base, kind: "estructura" as const, affected_rows: null, affected_exact: false };
  assert.match(describeImpact(index), /^No borra filas/);
  assert.equal(describeImpact({ ...index, table_rows: null }), "No cambia filas");
});

test("describe la ejecución", () => {
  const done = { affected_rows: 2, duration_ms: 5, result: null };
  assert.equal(describeExecution(done), "Ejecutado en 5 ms: 2 filas.");
  assert.equal(describeExecution({ ...done, affected_rows: null }), "Ejecutado en 5 ms.");
});
