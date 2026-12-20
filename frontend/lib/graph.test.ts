import assert from "node:assert/strict";
import { test } from "node:test";
import { createRequire } from "node:module";

import {
  cardColumns,
  cardWidth,
  firstTable,
  flippedRelations,
  limitedNeighborhood,
  mostConnected,
  neighborhood,
  roundedPath,
  searchTables,
  toElkGraph,
} from "./graph.ts";
import type { Relation, TableSchema } from "./types.ts";

const table = (
  name: string,
  columns: string[],
  comment: string | null = null,
): TableSchema => ({
  name,
  comment,
  columns: columns.map((c) => ({
    name: c,
    type: "INTEGER",
    comment: null,
    primary_key: c === "id",
  })),
});
const relation = (from: string, column: string, to: string): Relation => ({
  table: from,
  columns: [column],
  target_table: to,
  target_columns: ["id"],
  inferred: false,
});

const TABLES = [
  table("clientes", ["id", "nombre"], "Comercios que compran"),
  table("ventas", ["id", "cliente_id"]),
  table("pagos", ["id", "venta_id", "método"]),
];
const RELATIONS = [
  relation("ventas", "cliente_id", "clientes"),
  relation("pagos", "venta_id", "ventas"),
];

test("vecinas en ambas direcciones", () => {
  assert.deepEqual([...neighborhood("ventas", RELATIONS)].sort(), [
    "clientes",
    "pagos",
    "ventas",
  ]);
  assert.deepEqual([...neighborhood("pagos", RELATIONS)].sort(), [
    "pagos",
    "ventas",
  ]);
  assert.equal(mostConnected(TABLES, RELATIONS), "ventas");
  assert.equal(mostConnected([], []), undefined);
});

test("busca por tabla, comentario y columna sin tildes", () => {
  const names = (query: string) =>
    searchTables(TABLES, query).map((t) => t.name);
  assert.deepEqual(names("COMERCIOS"), ["clientes"]);
  assert.deepEqual(names("metodo"), ["pagos"]);
  assert.equal(names("").length, 3);
  assert.deepEqual(names("nada"), []);
});

test("una tabla ancha nunca oculta sus llaves", () => {
  const wide = table("ancha", [
    "id",
    ...Array.from({ length: 30 }, (_, i) => `c${i}`),
    "cliente_id",
  ]);
  const { columns, hidden } = cardColumns(wide, [
    relation("ancha", "cliente_id", "clientes"),
  ]);
  assert.equal(columns.length, 14);
  assert.equal(hidden, 18);
  assert.equal(columns.at(-1)?.name, "cliente_id");
});

test("ELK ubica las tablas sin encimarlas", async () => {
  const ELK = createRequire(import.meta.url)("elkjs/lib/elk.bundled.js");
  const self = relation("ventas", "cliente_id", "ventas");
  const result = await new ELK().layout(
    toElkGraph(TABLES, [...RELATIONS, self], [...RELATIONS, self]),
  );
  const [a, b, c] = result.children.sort(
    (p: { x: number }, q: { x: number }) => p.x - q.x,
  );
  assert.deepEqual([a.id, b.id, c.id], ["pagos", "ventas", "clientes"]);
  assert.ok(a.x + a.width < b.x && b.x + b.width < c.x);
  assert.equal(result.edges.length, 3);
  assert.ok(
    result.edges.every((e: { sections: unknown[] }) => e.sections.length === 1),
  );
});

test("esquinas redondeadas", () => {
  assert.equal(
    roundedPath([
      { x: 0, y: 0 },
      { x: 10, y: 0 },
    ]),
    "M0,0 L10,0",
  );
  assert.equal(
    roundedPath([
      { x: 0, y: 0 },
      { x: 20, y: 0 },
      { x: 20, y: 20 },
    ]),
    "M0,0 L14,0 Q20,0 20,6 L20,20",
  );
});

test("con más de 50 tablas no se elige ninguna de entrada", () => {
  const many = (n: number) =>
    Array.from({ length: n }, (_, i) => ({
      name: `t${i}`,
      comment: null,
      columns: [],
    }));
  assert.equal(firstTable(many(50), []), "t0");
  assert.equal(firstTable(many(51), []), null);
  assert.equal(firstTable([], []), null);
});

test("el diagrama de una tabla muy relacionada muestra primero las declaradas", () => {
  const rel = (from: string, inferred = false): Relation => ({
    table: from,
    columns: ["rna_id"],
    target_table: "rna",
    target_columns: ["id"],
    inferred,
  });
  const relations = [
    rel("zeta"),
    rel("alfa", true),
    rel("beta"),
    rel("rna"),
    rel("beta", true),
  ];
  const { names, hidden } = limitedNeighborhood("rna", relations, 2);
  assert.deepEqual([...names], ["rna", "beta", "zeta"]);
  assert.equal(hidden, 1);
  assert.equal(limitedNeighborhood("rna", relations).hidden, 0);
});

test("con muchas relacionadas de un lado, la mitad pasa al otro", () => {
  const into = (from: string): Relation => ({
    table: from,
    columns: ["rna_id"],
    target_table: "rna",
    target_columns: ["id"],
    inferred: false,
  });
  const few = ["a", "b", "c"].map(into);
  assert.equal(flippedRelations(few, "rna").size, 0);
  const many = ["a", "b", "c", "d", "e", "f", "g", "h"].map(into);
  assert.deepEqual(
    [...flippedRelations(many, "rna")].map((id) => id.split(".")[0]),
    ["e", "f", "g", "h"],
  );
  assert.equal(flippedRelations(many, null).size, 0);
  const edges = toElkGraph([], [], many, "rna").edges ?? [];
  assert.deepEqual(edges.at(-1)?.sources, ["out:rna.id"]);
  assert.deepEqual(edges[0].sources, ["out:a.rna_id"]);
});

test("el ancho de la tarjeta sigue al nombre más largo, con un tope", () => {
  assert.equal(cardWidth("ventas", [{ name: "id" }]), 210);
  const long = cardWidth("ensembl_pseudogene_exons", [{ name: "id" }]);
  assert.ok(long > 210 && long < 360, `${long}`);
  assert.ok(
    cardWidth("t", [{ name: "a_very_long_column_name_for_regions" }]) > 210,
  );
  assert.equal(cardWidth("x".repeat(80), []), 360);
});
