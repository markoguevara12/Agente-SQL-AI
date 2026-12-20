import assert from "node:assert/strict";
import { test } from "node:test";
import { describeProducts, describeTarget, findReplaced, parsePatterns } from "./rules.ts";
import type { RuleBook, RuleDraft } from "./types.ts";

const book: RuleBook = {
  groups: [{ id: 1, name: "Deck", patterns: ["LIM-*"] }],
  rules: [
    { id: 1, type: "stock_minimo", value: 20, group_id: 1, code: null },
    { id: 2, type: "stock_minimo", value: 5, group_id: null, code: null },
    { id: 3, type: "stock_minimo", value: 8, group_id: null, code: "BEB-0001" },
  ],
};
const draft: RuleDraft = {
  type: "stock_minimo", value: 1, group: null, code: null, patterns: [],
};

test("separa los códigos y quita repetidos", () => {
  assert.deepEqual(parsePatterns(" beb-*, BEB-*;lim-0001\n OTR-2 "), ["BEB-*", "LIM-0001", "OTR-2"]);
  assert.deepEqual(parsePatterns("  "), []);
});

test("encuentra la regla que se va a reemplazar", () => {
  assert.equal(findReplaced(book, { ...draft, group: " deck " })?.id, 1);
  assert.equal(findReplaced(book, draft)?.id, 2);
  assert.equal(findReplaced(book, { ...draft, code: "beb-0001" })?.id, 3);
  assert.equal(findReplaced(book, { ...draft, group: "Nuevo" }), undefined);
  assert.equal(findReplaced(book, { ...draft, type: "venta_grande" }), undefined);
});

test("dice a qué se aplica cada regla", () => {
  assert.deepEqual(book.rules.map((rule) => describeTarget(rule, book.groups)),
    ["Grupo Deck", "Todos los demás productos", "Producto BEB-0001"]);
});

test("cuenta los productos de un grupo", () => {
  assert.equal(describeProducts(24), "24 productos");
  assert.equal(describeProducts(1), "1 producto");
  assert.equal(describeProducts(0), "Ningún producto con esos códigos");
  assert.equal(describeProducts(null), null);
  assert.equal(describeProducts(undefined), null);
});
