"use client";

import { useState, type FormEvent } from "react";

type Cell = string | number | boolean | null;
type Answer = {
  sql: string;
  columns: string[];
  rows: Cell[][];
  truncated: boolean;
  duration_ms: number;
};
type Failure = { message: string; sql?: string | null };

function toFailure(body: unknown): Failure {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return { message: detail };
  if (detail && typeof detail === "object" && "message" in detail) {
    return detail as Failure;
  }
  return { message: "No se pudo responder la pregunta." };
}

function formatCell(value: Cell) {
  if (value === null) return "—";
  if (typeof value === "number") return value.toLocaleString("es-CR");
  if (typeof value === "boolean") return value ? "Sí" : "No";
  return value;
}

export function AskForm() {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setLoading(true);
    setAnswer(null);
    setFailure(null);
    try {
      const response = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });
      const body = await response.json().catch(() => null);
      if (response.ok) setAnswer(body);
      else setFailure(toFailure(body));
    } catch {
      setFailure({ message: "No hay conexión con el servidor." });
    } finally {
      setLoading(false);
    }
  }

  const sql = answer?.sql ?? failure?.sql;

  return (
    <section>
      <form onSubmit={handleSubmit}>
        <label htmlFor="question" className="mb-2 block font-medium">
          ¿Qué querés saber?
        </label>
        <div className="flex gap-2">
          <input
            id="question"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="¿Cuánto se vendió por mes en los últimos dos años?"
            required
            minLength={3}
            maxLength={500}
            className="min-w-0 flex-1 rounded border border-foreground/30 bg-transparent px-3 py-2"
          />
          <button
            type="submit"
            disabled={loading}
            className="rounded bg-foreground px-4 py-2 font-medium text-background disabled:opacity-50"
          >
            {loading ? "Consultando…" : "Preguntar"}
          </button>
        </div>
      </form>

      <div aria-live="polite" className="mt-6">
        {failure && (
          <p className="text-red-700 dark:text-red-400">{failure.message}</p>
        )}
        {answer && (
          <p className="mb-2 text-sm">
            {answer.rows.length === 0
              ? "La consulta no devolvió filas."
              : `${answer.rows.length.toLocaleString("es-CR")} filas en ${answer.duration_ms} ms.`}
            {answer.truncated && " Hay más: se muestran solo las primeras."}
          </p>
        )}
      </div>

      {answer && answer.rows.length > 0 && (
        <div className="max-h-[28rem] overflow-auto border border-foreground/20">
          <table className="w-full text-left text-sm">
            <thead className="sticky top-0 bg-background">
              <tr>
                {answer.columns.map((column, index) => (
                  <th key={index} scope="col" className="px-3 py-2 font-medium">
                    {column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {answer.rows.map((row, rowIndex) => (
                <tr key={rowIndex} className="border-t border-foreground/10">
                  {row.map((value, index) => (
                    <td
                      key={index}
                      className={`px-3 py-2 ${typeof value === "number" ? "text-right tabular-nums" : ""}`}
                    >
                      {formatCell(value)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {sql && (
        <details className="mt-4">
          <summary className="cursor-pointer">Ver el SQL</summary>
          <pre className="mt-2 overflow-x-auto border border-foreground/20 p-3 font-mono text-sm">
            {sql}
          </pre>
        </details>
      )}
    </section>
  );
}
