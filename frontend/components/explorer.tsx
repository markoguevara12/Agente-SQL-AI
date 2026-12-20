"use client";

import { List, PanelRight, Search, X } from "lucide-react";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { explainTable, QueryError } from "@/lib/client";
import {
  firstTable,
  LARGE_SCHEMA,
  limitedNeighborhood,
  MAX_NEIGHBORS,
  searchTables,
} from "@/lib/graph";
import { chatHandoff } from "@/lib/handoff";
import { setMenuOpen } from "@/lib/shell";
import type { DatabaseSchema } from "@/lib/types";
import { SchemaDiagram } from "./schema-diagram";
import { SidebarSlot } from "./sidebar-slot";
import { TableDetails, type ExplanationState } from "./table-details";

const plural = (n: number, one: string, many: string) =>
  `${n} ${n === 1 ? one : many}`;

export function Explorer({ schema }: { schema: DatabaseSchema }) {
  const { tables, relations } = schema;
  const router = useRouter();
  // Con muchas tablas se empieza por la lista: el diagrama de todas juntas no se lee
  const large = tables.length > LARGE_SCHEMA;
  const [selected, setSelected] = useState(() => firstTable(tables, relations));
  const [showAll, setShowAll] = useState(false);
  // En pantallas angostas el detalle es un panel deslizable, y empieza cerrado
  const [detailOnWide, setDetailOnWide] = useState(true);
  const [detailOnNarrow, setDetailOnNarrow] = useState(false);
  const [query, setQuery] = useState("");
  const [explanations, setExplanations] = useState<
    Record<string, ExplanationState>
  >({});

  const { visible, drawn, hidden } = useMemo(() => {
    if (showAll && !large)
      return { visible: tables, drawn: relations, hidden: 0 };
    if (selected === null) return { visible: [], drawn: [], hidden: 0 };
    const { names, hidden } = limitedNeighborhood(selected, relations);
    return {
      visible: tables.filter((t) => names.has(t.name)),
      drawn: relations.filter(
        (r) =>
          (r.table === selected && names.has(r.target_table)) ||
          (r.target_table === selected && names.has(r.table)),
      ),
      hidden,
    };
  }, [tables, relations, selected, showAll, large]);
  const matches = searchTables(tables, query);
  const table = tables.find((t) => t.name === selected) ?? null;
  const links = useMemo(() => {
    const count = new Map<string, number>();
    for (const r of relations) {
      count.set(r.table, (count.get(r.table) ?? 0) + 1);
      if (r.target_table !== r.table)
        count.set(r.target_table, (count.get(r.target_table) ?? 0) + 1);
    }
    return count;
  }, [relations]);
  const hasInferred = relations.some((r) => r.inferred);

  async function explain(name: string) {
    const save = (state: ExplanationState) =>
      setExplanations((all) => ({ ...all, [name]: state }));
    save({ status: "loading" });
    try {
      save({ status: "ready", data: await explainTable(name) });
    } catch (error) {
      const message =
        error instanceof QueryError
          ? error.message
          : "Ocurrió un error inesperado.";
      save({ status: "error", message });
    }
  }

  function select(name: string) {
    setSelected(name);
    setMenuOpen(false);
    setDetailOnNarrow(true);
    if (!explanations[name]) explain(name);
  }

  function ask(question: string) {
    chatHandoff.send({ kind: "ask", question, sql: null });
    router.push("/");
  }

  function toggleDetail() {
    if (matchMedia("(min-width: 64rem)").matches)
      setDetailOnWide(!detailOnWide);
    else setDetailOnNarrow(!detailOnNarrow);
  }

  return (
    <div className="flex h-full">
      <SidebarSlot path="/explorar">
        <div className="sticky top-0 z-10 bg-panel pb-2">
          <Search
            aria-hidden
            size={16}
            strokeWidth={1.75}
            className="absolute left-3 top-2.5 text-muted"
          />
          <input
            type="search"
            aria-label="Buscar tabla o columna"
            placeholder="Buscar tabla o columna"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            className="field pl-9 text-sm"
          />
        </div>
        <ul>
          {matches.map(({ name }) => (
            <li key={name}>
              <button
                type="button"
                aria-pressed={name === selected}
                onClick={() => select(name)}
                className="w-full truncate rounded-xl px-3 py-1.5 text-left font-mono text-sm transition-colors duration-150 hover:bg-hover aria-pressed:bg-hover aria-pressed:font-semibold"
              >
                {name}
              </button>
            </li>
          ))}
        </ul>
        {matches.length === 0 && (
          <p className="px-3 py-2 text-sm text-muted">
            Ninguna tabla coincide.
          </p>
        )}
      </SidebarSlot>

      {table === null ? (
        <div className="min-w-0 flex-1 overflow-y-auto p-6 max-lg:pt-16">
          <div className="mx-auto max-w-4xl">
            <h2 className="font-serif text-2xl">Elegí una tabla</h2>
            <p className="mt-1 text-muted">
              La base tiene {tables.length} tablas. El diagrama muestra la que
              elijas y las que se relacionan con ella.
            </p>
            <div className="relative mt-4">
              <Search
                aria-hidden
                size={16}
                strokeWidth={1.75}
                className="absolute left-3 top-2.5 text-muted"
              />
              <input
                type="search"
                aria-label="Buscar tabla o columna en la lista"
                placeholder="Buscar tabla o columna"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                className="field pl-9 text-sm"
              />
            </div>
            <p aria-live="polite" className="mt-3 text-sm text-muted">
              {matches.length === tables.length
                ? `${tables.length} tablas`
                : `${matches.length} de ${tables.length} tablas`}
            </p>
            <ul className="mt-2 grid grid-cols-[repeat(auto-fill,minmax(min(15rem,100%),1fr))] gap-2">
              {matches.map(({ name, columns }) => (
                <li key={name}>
                  <button
                    type="button"
                    onClick={() => select(name)}
                    className="card w-full p-3 text-left transition-colors duration-150 hover:bg-hover"
                  >
                    <span className="block truncate font-mono text-sm">
                      {name}
                    </span>
                    <span className="text-xs text-muted">
                      {plural(columns.length, "columna", "columnas")} ·{" "}
                      {plural(links.get(name) ?? 0, "relación", "relaciones")}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </div>
      ) : (
        <div className="relative min-w-0 flex-1">
          <SchemaDiagram
            tables={visible}
            relations={relations}
            drawn={drawn}
            selected={table.name}
            hub={showAll && !large ? null : table.name}
            onSelect={select}
          />
          <div className="pointer-events-none absolute inset-x-3 top-3 flex items-start justify-between gap-2 max-lg:pl-12">
            <div className="pointer-events-auto flex min-h-10 flex-wrap items-center gap-x-4 rounded-xl border border-line bg-raised px-3 py-1.5 text-sm shadow-soft">
              {large ? (
                <button
                  type="button"
                  onClick={() => setSelected(null)}
                  className="flex items-center gap-2 hover:underline"
                >
                  <List aria-hidden size={16} strokeWidth={1.75} />
                  Volver a la lista ({tables.length})
                </button>
              ) : (
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={showAll}
                    onChange={(event) => setShowAll(event.target.checked)}
                  />
                  Ver todas las tablas ({tables.length})
                </label>
              )}
              {hasInferred && (
                <p className="text-muted">
                  Línea punteada: relación deducida por los nombres
                </p>
              )}
              {hidden > 0 && (
                <p className="text-muted">
                  Muestra {MAX_NEIGHBORS} relacionadas; {hidden} más en el
                  detalle
                </p>
              )}
            </div>
            <button
              type="button"
              aria-label="Mostrar u ocultar el detalle de la tabla"
              title="Mostrar u ocultar el detalle de la tabla"
              onClick={toggleDetail}
              className="button-quiet pointer-events-auto size-10 shrink-0 p-0"
            >
              <PanelRight aria-hidden size={20} strokeWidth={1.75} />
            </button>
          </div>
        </div>
      )}

      {table !== null && detailOnNarrow && (
        <div
          aria-hidden
          onClick={() => setDetailOnNarrow(false)}
          className="fixed inset-0 z-20 bg-black/40 lg:hidden"
        />
      )}
      {table !== null && (
        <div
          onKeyDown={(event) =>
            event.key === "Escape" && setDetailOnNarrow(false)
          }
          className={`w-[340px] shrink-0 overflow-y-auto border-l border-line bg-surface p-5 max-lg:fixed max-lg:inset-y-0 max-lg:right-0 max-lg:z-30 max-lg:max-w-[88vw] max-lg:transition-[translate,visibility] max-lg:duration-200 ${detailOnNarrow ? "" : "max-lg:invisible max-lg:translate-x-full"} ${detailOnWide ? "" : "lg:hidden"}`}
        >
          <button
            type="button"
            aria-label="Cerrar el detalle"
            onClick={() => setDetailOnNarrow(false)}
            className="icon-button float-right -mr-2 -mt-2 lg:hidden"
          >
            <X aria-hidden size={20} strokeWidth={1.75} />
          </button>
          <TableDetails
            table={table}
            relations={relations}
            explanation={explanations[table.name]}
            onExplain={() => explain(table.name)}
            onAsk={ask}
            onSelect={select}
          />
        </div>
      )}
    </div>
  );
}
