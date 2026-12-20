"use client";

import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  BaseEdge,
  Controls,
  getSmoothStepPath,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  useReactFlow,
  useViewportStore,
  type Edge,
  type EdgeProps,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  cardColumns,
  flippedRelations,
  HEADER_HEIGHT,
  neighborhood,
  cardWidth,
  relationId,
  roundedPath,
  ROW_HEIGHT,
  toElkGraph,
  type Point,
} from "@/lib/graph";
import type { Relation, TableSchema } from "@/lib/types";
import { DiagramSkeleton } from "./diagram-skeleton";

type TableNode = Node<
  {
    table: TableSchema;
    columns: TableSchema["columns"];
    width: number;
    hidden: number;
    foreign: string[];
  },
  "table"
>;

type RelationEdge = Edge<{ route: Point[] }, "relation">;

const SelectedTable = createContext("");

function TableCard({ data }: NodeProps<TableNode>) {
  const selected = useContext(SelectedTable) === data.table.name;
  return (
    <div
      style={{ width: data.width }}
      className={`rounded-2xl bg-raised text-sm shadow-soft outline ${selected ? "outline-2 outline-accent-line" : "outline-axis"}`}
    >
      <p
        style={{ height: HEADER_HEIGHT }}
        title={data.table.name}
        className="flex items-center rounded-t-2xl border-b border-line bg-panel px-3 font-mono font-semibold"
      >
        {/* Si el nombre pasa el ancho máximo, se corta y se lee entero al pasar el mouse */}
        <span className="min-w-0 truncate">{data.table.name}</span>
      </p>
      {data.columns.map((column) => (
        <div
          key={column.name}
          style={{ height: ROW_HEIGHT }}
          className="relative flex items-center gap-2 px-3"
        >
          <Handle
            type="target"
            id={column.name}
            position={Position.Left}
            isConnectable={false}
          />
          <span
            title={column.name}
            className="min-w-0 flex-1 truncate font-mono text-xs"
          >
            {column.name}
          </span>
          <span className="text-xs text-muted">
            {[
              column.primary_key && "PK",
              data.foreign.includes(column.name) && "FK",
            ]
              .filter(Boolean)
              .join(" ")}
          </span>
          <Handle
            type="source"
            id={column.name}
            position={Position.Right}
            isConnectable={false}
          />
        </div>
      ))}
      {data.hidden > 0 && (
        <p style={{ height: ROW_HEIGHT }} className="px-3 text-xs text-muted">
          y {data.hidden} más
        </p>
      )}
    </div>
  );
}

/** Sigue la ruta de ELK, que esquiva las tablas, hasta que alguien arrastra una. */
function RelationLine({
  data,
  style,
  markerEnd,
  ...edge
}: EdgeProps<RelationEdge>) {
  const route = data?.route ?? [];
  const near = (point: Point | undefined, x: number, y: number) =>
    point !== undefined &&
    Math.abs(point.x - x) < 8 &&
    Math.abs(point.y - y) < 8;
  const inPlace =
    near(route[0], edge.sourceX, edge.sourceY) &&
    near(route.at(-1), edge.targetX, edge.targetY);
  const path = inPlace ? roundedPath(route) : getSmoothStepPath(edge)[0];
  return (
    <BaseEdge
      path={path}
      style={style}
      markerEnd={markerEnd}
      interactionWidth={0}
    />
  );
}

const nodeTypes = { table: TableCard };
const edgeTypes = { relation: RelationLine };

// Arriba flotan los controles. El zoom máximo evita tablas gigantes cuando son pocas.
const FIT = {
  padding: { top: "64px", right: "5%", bottom: "5%", left: "5%" },
  maxZoom: 1.6,
} as const;

/** Encuadra de nuevo al cambiar el tamaño, y acerca la tabla elegida con sus vecinas. */
function AutoFit({
  selected,
  relations,
}: {
  selected: string;
  relations: Relation[];
}) {
  const { fitView } = useReactFlow();
  const width = useViewportStore((state) => state.width);
  const height = useViewportStore((state) => state.height);
  const previous = useRef({ selected, width, height });
  const focus = useRef<{ id: string }[] | undefined>(undefined); // sin elegir, todo el diagrama

  useEffect(() => {
    const last = previous.current;
    previous.current = { selected, width, height };
    const chosen = last.selected !== selected;
    const resized = last.width !== width || last.height !== height;
    if (!width || !height || (!chosen && !resized)) return;
    if (chosen)
      focus.current = [...neighborhood(selected, relations)].map((id) => ({
        id,
      }));
    const still =
      !chosen || matchMedia("(prefers-reduced-motion: reduce)").matches;
    fitView({ ...FIT, nodes: focus.current, duration: still ? 0 : 300 });
  }, [selected, relations, width, height, fitView]);
  return null;
}

type Layout = { nodes: TableNode[]; routes: Map<string, Point[]> };

async function layoutTables(
  tables: TableSchema[],
  relations: Relation[],
  drawn: Relation[],
  hub: string | null,
): Promise<Layout> {
  // ELK pesa más de 1 MB: se descarga solo al abrir el explorador
  const { default: ELK } = await import("elkjs/lib/elk.bundled.js");
  const layout = await new ELK().layout(
    toElkGraph(tables, relations, drawn, hub),
  );
  const flipped = flippedRelations(drawn, hub);
  const positions = new Map(layout.children?.map((node) => [node.id, node]));
  const routes = new Map(
    layout.edges?.map((edge) => {
      const section = edge.sections?.[0];
      const points = section
        ? [section.startPoint, ...(section.bendPoints ?? []), section.endPoint]
        : [];
      // Las dibujadas al revés también terminan en la llave primaria, con su flecha
      return [edge.id, flipped.has(edge.id) ? points.reverse() : points];
    }),
  );
  const nodes = tables.map((table): TableNode => ({
    id: table.name,
    type: "table",
    position: {
      x: positions.get(table.name)?.x ?? 0,
      y: positions.get(table.name)?.y ?? 0,
    },
    data: {
      table,
      ...cardColumns(table, relations),
      width: cardWidth(table.name, cardColumns(table, relations).columns),
      foreign: relations
        .filter((r) => r.table === table.name)
        .flatMap((r) => r.columns),
    },
  }));
  return { nodes, routes };
}

/** Distribuciones ya calculadas, por tablas y relaciones: volver a una es instantáneo. */
const layouts = new Map<string, Layout>();

async function loadLayout(
  key: string,
  ...graph: [TableSchema[], Relation[], Relation[], string | null]
): Promise<Layout> {
  const known = layouts.get(key);
  if (known) return known;
  const layout = await layoutTables(...graph);
  layouts.set(key, layout);
  return layout;
}

export function SchemaDiagram({
  tables,
  relations,
  drawn,
  selected,
  hub,
  onSelect,
}: {
  tables: TableSchema[];
  /** Todas las relaciones: marcan qué columnas son llaves. */
  relations: Relation[];
  /** Las que se dibujan, entre las tablas visibles. */
  drawn: Relation[];
  selected: string;
  /** La tabla del centro, si se muestran solo sus relacionadas. */
  hub: string | null;
  onSelect: (table: string) => void;
}) {
  const layoutKey = useMemo(
    () => JSON.stringify([tables, relations, drawn, hub]),
    [tables, relations, drawn, hub],
  );
  const [latest, setLatest] = useState<(Layout & { key: string }) | null>(null);
  const known = layouts.get(layoutKey);
  // Mientras se calcula otra, queda a la vista la anterior
  const layout = useMemo(
    () => (known ? { key: layoutKey, ...known } : latest),
    [known, layoutKey, latest],
  );
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let current = true;
    loadLayout(layoutKey, tables, relations, drawn, hub).then(
      (result) => {
        if (!current) return;
        setLatest({ key: layoutKey, ...result });
        setFailed(false);
      },
      (error) => {
        console.error("No se pudo acomodar el diagrama:", error);
        if (current) setFailed(true);
      },
    );
    return () => {
      current = false;
    };
  }, [layoutKey, tables, relations, drawn, hub]);

  const edges = useMemo<RelationEdge[]>(() => {
    const routes = layout?.routes;
    return (
      drawn
        // Mientras se recalcula, el diagrama anterior no conoce las relaciones nuevas
        .filter((r) => routes?.has(relationId(r)))
        .map((r) => {
          const active = r.table === selected || r.target_table === selected;
          const color = active ? "var(--accent-line)" : "var(--edge)";
          return {
            id: relationId(r),
            source: r.table,
            sourceHandle: r.columns[0],
            target: r.target_table,
            targetHandle: r.target_columns[0],
            type: "relation",
            data: { route: routes?.get(relationId(r)) ?? [] },
            style: {
              stroke: color,
              strokeWidth: active ? 2 : 1,
              strokeDasharray: r.inferred ? "6 4" : undefined,
            },
            markerEnd: { type: MarkerType.ArrowClosed, color },
            zIndex: active ? 1 : 0,
          };
        })
    );
  }, [layout, drawn, selected]);

  if (failed)
    return (
      <p className="p-6 pt-16 text-danger">No se pudo dibujar el diagrama.</p>
    );
  if (!layout) return <DiagramSkeleton />;
  return (
    <SelectedTable value={selected}>
      <ReactFlow
        key={layout.key} // otro conjunto de tablas: posiciones y encuadre nuevos
        defaultNodes={layout.nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        onNodeClick={(_, node) => onSelect(node.id)}
        nodesConnectable={false}
        nodesFocusable={false} // con teclado se elige desde la lista de tablas
        edgesFocusable={false}
        deleteKeyCode={null}
        minZoom={0.1}
        maxZoom={2}
        fitView
        fitViewOptions={FIT}
      >
        <AutoFit selected={selected} relations={relations} />
        <Controls showInteractive={false} />
      </ReactFlow>
    </SelectedTable>
  );
}
