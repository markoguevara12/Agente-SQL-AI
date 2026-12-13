import assert from "node:assert/strict";
import { test } from "node:test";
import { searchHistory } from "./history.ts";

const entry = (question: string) => ({ question, sql: "", date: "", database: "postgresql" });

test("busca todas las palabras sin importar el orden, las tildes ni las mayúsculas", () => {
  const history = [entry("¿Cuánto se vendió en Limón?"), entry("¿Cuántos clientes hay en Limón?")];
  const search = (query: string) => searchHistory(history, query).map((e) => history.indexOf(e));
  assert.deepEqual(search("LIMON vendio"), [0]);
  assert.deepEqual(search("cuant limón"), [0, 1]);
  assert.deepEqual(search("  "), [0, 1]);
  assert.deepEqual(search("heredia"), []);
});
