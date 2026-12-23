import assert from "node:assert/strict";
import { test } from "node:test";
import { describeExecution, describeImpact } from "./admin.ts";
import type { Proposal } from "./types.ts";
import { noIndex, privateHeaders } from "./private.ts";
import { visitorHeaders } from "./visitor.ts";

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

test("en la demo, la ejecución avisa que se revirtió", () => {
  const reverted = { affected_rows: 2, duration_ms: 5, result: null, reverted: true };
  assert.equal(describeExecution(reverted), "Ejecutado en 5 ms: 2 filas. Los cambios se revirtieron.");
});

test("la IP del visitante viaja solo con el secreto compartido", () => {
  const forwarded = { "x-forwarded-for": "203.0.113.5, 10.0.0.1" };
  const request = new Request("http://x/api/ask", { headers: forwarded });
  assert.deepEqual(visitorHeaders(request, "secreto"), {
    "X-Client-IP": "203.0.113.5",
    "X-Demo-Proxy": "secreto",
  });
  assert.deepEqual(visitorHeaders(request, undefined), {});
  const real = new Request("http://x", { headers: { "x-real-ip": "198.51.100.2" } });
  assert.equal(visitorHeaders(real, "s")["X-Client-IP"], "198.51.100.2");
});

test("el secreto de la versión privada viaja solo si está definido", () => {
  assert.deepEqual(privateHeaders("secreto"), { "X-Private-Proxy": "secreto" });
  assert.deepEqual(privateHeaders(undefined), {});
  assert.deepEqual(privateHeaders(""), {});
});

test("solo NOINDEX=true pide que no se indexe", () => {
  assert.equal(noIndex("true"), true);
  assert.equal(noIndex(undefined), false);
  assert.equal(noIndex("false"), false);
});
