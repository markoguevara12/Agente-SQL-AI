"use client";

import { Download, Trash2 } from "lucide-react";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { askQuestion, executeSql, QueryError } from "@/lib/client";
import { downloadCsv } from "@/lib/csv";
import { questionHandoff } from "@/lib/handoff";
import { addToHistory, clearHistory, useHistory } from "@/lib/history";
import type { Database, QueryResult, RuleProposal } from "@/lib/types";
import { PlanPanel } from "./plan-panel";
import { QuestionBox } from "./question-box";
import { ResultChart } from "./result-chart";
import { ResultTable } from "./result-table";
import { RuleProposalView } from "./rule-proposal";
import { SqlEditor } from "./sql-editor";

const EXAMPLES = [
  "¿Cuánto se vendió por mes en los últimos dos años?",
  "¿Cuáles son los 10 productos con más margen en Guanacaste?",
  "¿Qué vendedor tiene el ticket promedio más alto por sucursal?",
  "¿Qué productos están por debajo del inventario mínimo?",
  "¿Qué clientes no compran desde hace más de 90 días?",
  "¿Qué porcentaje de pagos se hace por SINPE en cada provincia?",
];

type Turn = {
  id: number;
  question: string;
  busy: boolean;
  sql: string | null;
  result: QueryResult | null;
  /** Si en lugar de preguntar se dictó una regla de negocio. */
  proposal: RuleProposal | null;
  error: string | null;
};

function describeResult(result: QueryResult) {
  const count = result.rows.length;
  if (count === 0) return "La consulta no devolvió filas.";
  const rows = `${count.toLocaleString("es-CR")} ${count === 1 ? "fila" : "filas"}`;
  const more = result.truncated
    ? " Hay más: la tabla, el gráfico y el CSV incluyen solo las primeras."
    : "";
  return `${rows} en ${result.duration_ms.toLocaleString("es-CR")} ms.${more}`;
}

function TurnView({
  turn,
  canAnalyze,
  onRun,
}: {
  turn: Turn;
  canAnalyze: boolean;
  onRun: (sql: string) => void;
}) {
  const { result } = turn;
  return (
    <article className="appear mb-10 border-b border-line pb-10" aria-busy={turn.busy}>
      <h2 className="mb-4 text-2xl font-medium text-balance">{turn.question}</h2>
      <div aria-live="polite">
        {turn.busy && <p className="prose-answer text-muted motion-safe:animate-pulse">Consultando…</p>}
        {turn.error && <p className="prose-answer text-danger">{turn.error}</p>}
        {result && !turn.busy && <p className="text-sm text-muted">{describeResult(result)}</p>}
      </div>

      {turn.proposal && <RuleProposalView proposal={turn.proposal} />}

      {result && result.rows.length > 0 && (
        <div className={turn.busy ? "opacity-50" : ""}>
          <ResultChart result={result} />
          <div className="mt-3">
            <ResultTable result={result} />
          </div>
          <button
            type="button"
            onClick={() => downloadCsv(result.columns, result.rows)}
            className="button-quiet mt-3"
          >
            <Download aria-hidden size={16} strokeWidth={1.75} />
            Exportar a CSV
          </button>
        </div>
      )}

      {turn.sql && (
        // La clave reinicia el editor cuando cambia el SQL ejecutado
        <SqlEditor
          key={turn.sql}
          sql={turn.sql}
          busy={turn.busy}
          defaultOpen={turn.error !== null}
          onRun={onRun}
        />
      )}
      {canAnalyze && turn.sql && result && !turn.busy && (
        <PlanPanel key={`plan ${turn.sql}`} sql={turn.sql} question={turn.question} />
      )}
    </article>
  );
}

export function Chat({ database }: { database: Database | null }) {
  const databaseName = database?.name ?? "";
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState("");
  const history = useHistory(databaseName);
  const nextId = useRef(1);
  const lastTurn = useRef<HTMLDivElement>(null);
  const busy = turns.some((turn) => turn.busy);

  useEffect(() => {
    if (turns.length > 0) lastTurn.current?.scrollIntoView({ block: "start" });
  }, [turns.length]);

  function update(id: number, changes: Partial<Turn>) {
    setTurns((all) => all.map((turn) => (turn.id === id ? { ...turn, ...changes } : turn)));
  }

  function addTurn(text: string, sql: string | null) {
    const id = nextId.current++;
    const turn = { id, question: text, busy: true, sql, result: null, proposal: null, error: null };
    setTurns((all) => [...all, turn]);
    return id;
  }

  async function run(
    id: number,
    text: string,
    sql: string | null,
    request: () => Promise<QueryResult | RuleProposal>,
  ) {
    try {
      const result = await request();
      if ("rule" in result) {
        update(id, { busy: false, proposal: result });
        return;
      }
      update(id, { busy: false, result, sql: result.sql, error: null });
      addToHistory(databaseName, text, result.sql);
    } catch (error) {
      const known = error instanceof QueryError ? error : null;
      update(id, {
        busy: false,
        result: null,
        sql: known?.sql ?? sql,
        error: known?.message ?? "Ocurrió un error inesperado.",
      });
    }
  }

  function ask(text: string) {
    if (busy) return;
    // La última respuesta da contexto a preguntas como «¿y en Heredia?»
    const last = turns.findLast((turn) => turn.result && turn.sql);
    const previous = last?.sql ? { question: last.question, sql: last.sql } : null;
    setQuestion("");
    run(addTurn(text, null), text, null, () => askQuestion(text, previous));
  }

  // Pregunta elegida en el explorador. Al volver, Next.js reutiliza el chat y repite el efecto.
  const onPendingQuestion = useEffectEvent((pending: string) => {
    if (busy) setQuestion(pending);
    else ask(pending);
  });
  useEffect(() => questionHandoff.receive((pending) => onPendingQuestion(pending)), []);

  function rerunFromHistory(text: string, sql: string) {
    if (busy) return;
    run(addTurn(text, sql), text, sql, () => executeSql(sql, text));
  }

  function runEdited(turn: Turn, sql: string) {
    if (busy) return;
    update(turn.id, { busy: true, error: null });
    run(turn.id, turn.question, sql, () => executeSql(sql, turn.question));
  }

  return (
    <div className="grid w-full flex-1 grid-rows-[auto_1fr] lg:grid-cols-[17rem_minmax(0,1fr)] lg:grid-rows-1">
      <aside className="border-b border-line bg-panel lg:border-b-0 lg:border-r">
        <div className="px-3 py-4 lg:sticky lg:top-0 lg:max-h-dvh lg:overflow-y-auto lg:py-6">
          <h2 className="px-2 font-sans text-xs font-medium text-muted">Historial</h2>
          {history.length === 0 ? (
            <p className="mt-2 px-2 text-sm text-muted">Tus preguntas se guardan en este navegador.</p>
          ) : (
            <>
              <ul className="mt-2 max-h-32 overflow-y-auto lg:max-h-none">
                {history.map((entry) => (
                  <li key={`${entry.date}${entry.question}`}>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => rerunFromHistory(entry.question, entry.sql)}
                      className="w-full rounded-[10px] px-2 py-1.5 text-left text-sm transition-colors duration-150 hover:bg-hover disabled:opacity-50"
                    >
                      {entry.question}
                    </button>
                  </li>
                ))}
              </ul>
              <button
                type="button"
                onClick={() => clearHistory(databaseName)}
                className="button-quiet ml-2 mt-3"
              >
                <Trash2 aria-hidden size={16} strokeWidth={1.75} />
                Borrar historial
              </button>
            </>
          )}
        </div>
      </aside>

      <main className="mx-auto flex w-full min-w-0 max-w-3xl flex-col px-4">
        <div className="flex-1 py-10">
          {turns.length === 0 && (
            <section>
              <h2 className="mb-6 text-3xl font-medium">Preguntale algo a la base</h2>
              <ul className="space-y-2">
                {EXAMPLES.map((example) => (
                  <li key={example}>
                    <button
                      type="button"
                      onClick={() => ask(example)}
                      className="card w-full px-4 py-3 text-left transition-colors duration-150 hover:border-axis hover:bg-hover"
                    >
                      {example}
                    </button>
                  </li>
                ))}
              </ul>
              <p className="mt-4 text-sm text-muted">
                También podés enseñarle tus criterios: «para bebidas, avisame cuando queden menos de
                20».
              </p>
            </section>
          )}
          {turns.map((turn, index) => (
            <div
              key={turn.id}
              ref={index === turns.length - 1 ? lastTurn : undefined}
              // El último turno ocupa la pantalla: así queda arriba aunque la respuesta tarde
              className="scroll-mt-6 last:min-h-[calc(100dvh-10rem)]"
            >
              <TurnView
                turn={turn}
                // El análisis de planes solo está hecho para PostgreSQL
                canAnalyze={database?.engine === "postgresql"}
                onRun={(sql) => runEdited(turn, sql)}
              />
            </div>
          ))}
        </div>

        <div className="sticky bottom-0 bg-surface pb-5 pt-2">
          <QuestionBox value={question} busy={busy} onChange={setQuestion} onAsk={ask} />
        </div>
      </main>
    </div>
  );
}
