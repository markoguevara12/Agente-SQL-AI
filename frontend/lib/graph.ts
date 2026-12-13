import type { ElkNode } from "elkjs/lib/elk-api";
import type { Relation, TableSchema } from "./types.ts";

export const NODE_WIDTH = 210;
export const HEADER_HEIGHT = 36;
export const ROW_HEIGHT = 24;
const MAX_COLUMNS = 14;

/** La tabla y las que se conectan con ella en forma directa. */
export function neighborhood(table: string, relations: Relation[]) {
  const names = new Set([table]);
  for (const relation of relations) {
    if (relation.table === table) names.add(relation.target_table);
    if (relation.target_table === table) names.add(relation.table);
  }
  return names;
}

/** La tabla con más relaciones: el mejor punto de partida para quien no conoce la base. */
export function mostConnected(tables: TableSchema[], relations: Relation[]) {
  const count = (name: string) =>
    relations.filter((r) => r.table === name || r.target_table === name).length;
  return tables.reduce<TableSchema | null>(
    (best, table) => (!best || count(table.name) > count(best.name) ? table : best),
    null,
  )?.name;
}

function simplify(text: string) {
  return text.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
}

/** Busca por nombre de tabla, comentario o columna, sin distinguir tildes. */
export function searchTables(tables: TableSchema[], query: string) {
  const text = simplify(query.trim());
  return tables.filter((table) =>
    [table.name, table.comment ?? "", ...table.columns.map((c) => c.name)].some((value) =>
      simplify(value).includes(text),
    ),
  );
}

/** En tablas muy anchas la tarjeta muestra las llaves y las primeras columnas. */
export function cardColumns(table: TableSchema, relations: Relation[]) {
  const linked = new Set(
    relations.flatMap((r) => [
      ...(r.table === table.name ? r.columns : []),
      ...(r.target_table === table.name ? r.target_columns : []),
    ]),
  );
  const isKey = (column: TableSchema["columns"][number]) =>
    column.primary_key || linked.has(column.name);
  let free = MAX_COLUMNS - table.columns.filter(isKey).length;
  const columns = table.columns.filter((column) => isKey(column) || free-- > 0);
  return { columns, hidden: table.columns.length - columns.length };
}

export function cardHeight(columnCount: number, hidden: number) {
  return HEADER_HEIGHT + ROW_HEIGHT * (columnCount + (hidden > 0 ? 1 : 0));
}

export function relationId(relation: Relation) {
  return `${relation.table}.${relation.columns.join("+")}>${relation.target_table}.${relation.target_columns.join("+")}`;
}

/** Grafo para ELK: las líneas salen de la llave foránea y llegan a la llave primaria. */
export function toElkGraph(tables: TableSchema[], relations: Relation[], drawn: Relation[]): ElkNode {
  return {
    id: "root",
    layoutOptions: {
      "elk.algorithm": "layered",
      "elk.direction": "RIGHT",
      "elk.spacing.nodeNode": "32",
      "elk.layered.spacing.nodeNodeBetweenLayers": "56",
      "elk.layered.nodePlacement.strategy": "NETWORK_SIMPLEX",
    },
    children: tables.map((table) => {
      const { columns, hidden } = cardColumns(table, relations);
      return {
        id: table.name,
        width: NODE_WIDTH,
        height: cardHeight(columns.length, hidden),
        layoutOptions: { "elk.portConstraints": "FIXED_POS" },
        ports: columns.flatMap((column, index) => {
          const y = HEADER_HEIGHT + ROW_HEIGHT * (index + 0.5);
          return [
            { id: `in:${table.name}.${column.name}`, x: 0, y, width: 0, height: 0,
              layoutOptions: { "elk.port.side": "WEST" } },
            { id: `out:${table.name}.${column.name}`, x: NODE_WIDTH, y, width: 0, height: 0,
              layoutOptions: { "elk.port.side": "EAST" } },
          ];
        }),
      };
    }),
    edges: drawn.map((r) => ({
      id: relationId(r),
      sources: [`out:${r.table}.${r.columns[0]}`],
      targets: [`in:${r.target_table}.${r.target_columns[0]}`],
    })),
  };
}

export type Point = { x: number; y: number };

/** Trazo de una ruta de ELK con las esquinas redondeadas. */
export function roundedPath(points: Point[], radius = 6) {
  const towards = (from: Point, to: Point, distance: number) => {
    const length = Math.hypot(to.x - from.x, to.y - from.y) || 1;
    const ratio = Math.min(distance / length, 0.5);
    return `${from.x + (to.x - from.x) * ratio},${from.y + (to.y - from.y) * ratio}`;
  };
  return points
    .map((point, index) => {
      const here = `${point.x},${point.y}`;
      if (index === 0) return `M${here}`;
      if (index === points.length - 1) return `L${here}`;
      const start = towards(point, points[index - 1], radius);
      return `L${start} Q${here} ${towards(point, points[index + 1], radius)}`;
    })
    .join(" ");
}
