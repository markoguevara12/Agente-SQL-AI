import assert from "node:assert/strict";
import { test } from "node:test";
import { tokenizeSql } from "./sql-tokens.ts";

const kinds = (sql: string) =>
  tokenizeSql(sql)
    .filter((token) => token.text.trim())
    .map((token) => `${token.kind}:${token.text.trim()}`);

test("distingue palabras clave, funciones, números y nombres", () => {
  assert.deepEqual(kinds("SELECT round(total, 2) FROM ventas"), [
    "keyword:SELECT",
    "function:round",
    "plain:(total,",
    "number:2",
    "plain:)",
    "keyword:FROM",
    "plain:ventas",
  ]);
});

test("el contenido de textos, comentarios y nombres entre comillas no se colorea como SQL", () => {
  assert.deepEqual(kinds("'it''s; DROP TABLE x'"), ["string:'it''s; DROP TABLE x'"]);
  assert.deepEqual(kinds("-- SELECT 1\n1"), ["comment:-- SELECT 1", "number:1"]);
  assert.deepEqual(kinds('"order" [from]'), ['plain:"order" [from]']);
});

test("nunca cambia el texto, aunque esté incompleto", () => {
  for (const sql of [
    "",
    "SELECT 'sin cerrar",
    "/* sin cerrar",
    'SELECT "a',
    "SELECT año, [x\nFROM t",
    "WITH v AS (\n\tSELECT 1.5e3 -- fin\n)\n\n",
  ]) {
    assert.equal(tokenizeSql(sql).map((token) => token.text).join(""), sql);
  }
});
