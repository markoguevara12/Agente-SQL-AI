"use client";

import { useEffect, useEffectEvent, useRef, useState, type FormEvent } from "react";
import { askQuestion, executeSql, QueryError } from "@/lib/client";
import { downloadCsv } from "@/lib/csv";
import { questionHandoff } from "@/lib/handoff";
import { addToHistory, clearHistory, useHistory } from "@/lib/history";
import type { Database, QueryResult, RuleProposal } from "@/lib/types";
import { PlanPanel } from "./plan-panel";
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
    <article className="mb-8 border-b border-line pb-8" aria-busy={turn.busy}>
      <h2 className="mb-3 text-lg font-semibold text-balance">{turn.question}</h2>
      <div aria-live="polite">
        {turn.busy && <p className="text-muted">Consultando…</p>}
        {turn.error && <p className="text-danger">{turn.error}</p>}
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

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const text = question.trim();
    if (text.length >= 3) ask(text);
  }

  return (
    <div className="mx-auto grid w-full max-w-6xl flex-1 grid-rows-[auto_1fr] gap-x-8 px-4 lg:grid-cols-[16rem_minmax(0,1fr)] lg:grid-rows-1">
      <aside className="pt-6 lg:sticky lg:top-0 lg:max-h-dvh lg:self-start lg:overflow-y-auto lg:pb-6">
        <h2 className="font-medium">Historial</h2>
        {history.length === 0 ? (
          <p className="mt-2 text-sm text-muted">Tus preguntas se guardan en este navegador.</p>
        ) : (
          <>
            <ul className="mt-2 max-h-32 overflow-y-auto lg:max-h-none">
              {history.map((entry) => (
                <li key={`${entry.date}${entry.question}`}>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => rerunFromHistory(entry.question, entry.sql)}
                    className="w-full rounded px-2 py-1.5 text-left text-sm hover:bg-line disabled:opacity-50"
                  >
                    {entry.question}
                  </button>
                </li>
              ))}
            </ul>
            <button type="button" onClick={() => clearHistory(databaseName)} className="button-quiet mt-3">
              Borrar historial
            </button>
          </>
        )}
      </aside>

      <main className="flex min-w-0 flex-col">
        <div className="flex-1 py-6">
          {turns.length === 0 && (
            <section>
              <h2 className="mb-3 text-lg font-semibold">Preguntale algo a la base</h2>
              <ul className="space-y-2">
                {EXAMPLES.map((example) => (
                  <li key={example}>
                    <button
                      type="button"
                      onClick={() => ask(example)}
                      className="w-full rounded border border-line px-3 py-2 text-left hover:bg-line"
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
              className="scroll-mt-6 last:min-h-[calc(100dvh-8rem)]"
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

        <form
          onSubmit={handleSubmit}
          className="sticky bottom-0 flex gap-2 border-t border-line bg-surface py-4"
        >
          <input
            aria-label="Tu pregunta"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="¿Cuánto se vendió en Heredia este año?"
            required
            minLength={3}
            maxLength={500}
            className="min-w-0 flex-1 rounded border border-axis bg-surface px-3 py-2"
          />
          <button type="submit" disabled={busy} className="button-primary">
            Preguntar
          </button>
        </form>
      </main>
    </div>
  );
}
