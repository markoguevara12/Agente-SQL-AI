import { Sparkles } from "lucide-react";
import type { Explanation, Relation, TableSchema } from "@/lib/types";

export type ExplanationState =
  | { status: "loading" }
  | { status: "ready"; data: Explanation }
  | { status: "error"; message: string };

function ExplanationView({
  state,
  onExplain,
  onAsk,
}: {
  state: ExplanationState | undefined;
  onExplain: () => void;
  onAsk: (question: string) => void;
}) {
  if (!state) {
    return (
      <button type="button" onClick={onExplain} className="button-primary">
        <Sparkles aria-hidden size={16} strokeWidth={1.75} />
        Explicar con IA
      </button>
    );
  }
  if (state.status === "loading") return <p className="text-muted">Preparando la explicación…</p>;
  if (state.status === "error") {
    return (
      <>
        <p className="mb-2 text-danger">{state.message}</p>
        <button type="button" onClick={onExplain} className="button-quiet">
          Reintentar
        </button>
      </>
    );
  }
  return (
    <>
      <p className="prose-answer appear">{state.data.description}</p>
      <h3 className="mb-2 mt-4 font-medium">Preguntas para empezar</h3>
      <ul className="space-y-2">
        {state.data.questions.map((question) => (
          <li key={question}>
            <button
              type="button"
              onClick={() => onAsk(question)}
              className="button-quiet w-full justify-start py-2 text-left"
            >
              {question}
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

export function TableDetails({
  table,
  relations,
  explanation,
  onExplain,
  onAsk,
  onSelect,
}: {
  table: TableSchema;
  relations: Relation[];
  explanation: ExplanationState | undefined;
  onExplain: () => void;
  onAsk: (question: string) => void;
  onSelect: (table: string) => void;
}) {
  const own = relations.filter((r) => r.table === table.name || r.target_table === table.name);
  return (
    <section aria-label={`Detalle de ${table.name}`}>
      <h2 className="break-words font-mono text-lg font-semibold">{table.name}</h2>
      {table.comment && <p className="text-sm text-muted">{table.comment}</p>}
      <div className="mt-4" aria-live="polite">
        <ExplanationView state={explanation} onExplain={onExplain} onAsk={onAsk} />
      </div>

      <h3 className="mb-1 mt-6 font-medium">Relaciones</h3>
      {own.length === 0 && <p className="text-sm text-muted">Esta tabla no tiene relaciones.</p>}
      <ul className="text-sm">
        {own.map((r) => {
          const other = r.table === table.name ? r.target_table : r.table;
          return (
            <li key={`${r.table}.${r.columns}.${r.target_table}`} className="py-1">
              <button
                type="button"
                onClick={() => onSelect(other)}
                className="link text-left"
              >
                {other}
              </button>{" "}
              <span className="text-muted">
                por <span className="font-mono">{`${r.table}.${r.columns.join(", ")}`}</span>
                {r.inferred && " (deducida)"}
              </span>
            </li>
          );
        })}
      </ul>

      <h3 className="mb-1 mt-6 font-medium">Columnas</h3>
      <dl className="text-sm">
        {table.columns.map((column) => (
          <div key={column.name} className="border-t border-line py-2.5">
            <dt className="flex justify-between gap-2">
              <span className="font-mono">{column.name}</span>
              <span className="text-right text-xs text-muted">
                {column.type.toLowerCase()}
                {column.primary_key && ", llave primaria"}
              </span>
            </dt>
            {column.comment && <dd className="text-muted">{column.comment}</dd>}
          </div>
        ))}
      </dl>
    </section>
  );
}
