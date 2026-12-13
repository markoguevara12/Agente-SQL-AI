"use client";

import { Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { explainTable, QueryError } from "@/lib/client";
import { mostConnected, neighborhood, searchTables } from "@/lib/graph";
import { questionHandoff } from "@/lib/handoff";
import type { DatabaseSchema } from "@/lib/types";
import { SchemaDiagram } from "./schema-diagram";
import { TableDetails, type ExplanationState } from "./table-details";

export function Explorer({ schema }: { schema: DatabaseSchema }) {
  const { tables, relations } = schema;
  const router = useRouter();
  const [selected, setSelected] = useState(
    () => mostConnected(tables, relations) ?? tables[0].name,
  );
  const [showAll, setShowAll] = useState(false);
  const [query, setQuery] = useState("");
  const [explanations, setExplanations] = useState<Record<string, ExplanationState>>({});

  const { visible, drawn } = useMemo(() => {
    if (showAll) return { visible: tables, drawn: relations };
    const names = neighborhood(selected, relations);
    return {
      visible: tables.filter((t) => names.has(t.name)),
      drawn: relations.filter((r) => r.table === selected || r.target_table === selected),
    };
  }, [tables, relations, selected, showAll]);
  const matches = searchTables(tables, query);
  const table = tables.find((t) => t.name === selected) ?? tables[0];
  const hasInferred = relations.some((r) => r.inferred);

  async function explain(name: string) {
    const save = (state: ExplanationState) =>
      setExplanations((all) => ({ ...all, [name]: state }));
    save({ status: "loading" });
    try {
      save({ status: "ready", data: await explainTable(name) });
    } catch (error) {
      const message =
        error instanceof QueryError ? error.message : "Ocurrió un error inesperado.";
      save({ status: "error", message });
    }
  }

  function select(name: string) {
    setSelected(name);
    if (!explanations[name]) explain(name);
  }

  function ask(question: string) {
    questionHandoff.send(question);
    router.push("/");
  }

  return (
    <div className="grid flex-1 gap-6 py-6 lg:h-[calc(100dvh-3.5rem-1px)] lg:flex-none lg:grid-cols-[12rem_minmax(0,1fr)_20rem] lg:grid-rows-1">
      <aside className="flex min-h-0 flex-col">
        <div className="relative">
          <Search aria-hidden size={16} strokeWidth={1.75} className="absolute left-3 top-2.5 text-muted" />
          <input
            type="search"
            aria-label="Buscar tabla o columna"
            placeholder="Buscar"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            className="field pl-9 text-sm"
          />
        </div>
        <ul className="mt-2 max-h-40 overflow-y-auto lg:max-h-none">
          {matches.map(({ name }) => (
            <li key={name}>
              <button
                type="button"
                aria-pressed={name === selected}
                onClick={() => select(name)}
                className="w-full rounded-[10px] px-3 py-1.5 text-left font-mono text-sm transition-colors duration-150 hover:bg-hover aria-pressed:bg-panel aria-pressed:font-semibold"
              >
                {name}
              </button>
            </li>
          ))}
        </ul>
        {matches.length === 0 && (
          <p className="px-3 py-2 text-sm text-muted">Ninguna tabla coincide.</p>
        )}
      </aside>

      <div className="flex min-h-0 flex-col">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-sm">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={showAll}
              onChange={(event) => setShowAll(event.target.checked)}
            />
            Ver todas las tablas ({tables.length})
          </label>
          {hasInferred && (
            <p className="text-muted">Línea punteada: relación deducida por los nombres</p>
          )}
        </div>
        <div className="h-[26rem] overflow-hidden rounded-xl border border-line bg-panel/50 lg:h-auto lg:min-h-0 lg:flex-1">
          <SchemaDiagram
            tables={visible}
            relations={relations}
            drawn={drawn}
            selected={selected}
            onSelect={select}
          />
        </div>
      </div>

      <div className="min-h-0 lg:overflow-y-auto lg:pr-2">
        <TableDetails
          table={table}
          relations={relations}
          explanation={explanations[table.name]}
          onExplain={() => explain(table.name)}
          onAsk={ask}
          onSelect={select}
        />
      </div>
    </div>
  );
}
