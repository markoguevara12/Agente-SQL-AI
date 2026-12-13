"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { analyzePlan, QueryError } from "@/lib/client";
import { proposalHandoff } from "@/lib/handoff";
import type { PlanAnalysis, PlanStep } from "@/lib/types";

const number = (value: number) => value.toLocaleString("es-CR", { maximumFractionDigits: 1 });

function StepsTable({ steps }: { steps: PlanStep[] }) {
  return (
    <div
      className="max-h-96 overflow-auto rounded border border-line"
      tabIndex={0}
      role="region"
      aria-label="Pasos del plan"
    >
      <table className="w-full text-left text-sm">
        <thead className="sticky top-0 bg-surface shadow-[0_1px_0_var(--axis)]">
          <tr>
            <th scope="col" className="px-3 py-2 font-medium">Paso</th>
            <th scope="col" className="whitespace-nowrap px-3 py-2 text-right font-medium">
              Acumulado (ms)
            </th>
            <th scope="col" className="px-3 py-2 text-right font-medium">Filas</th>
            <th scope="col" className="px-3 py-2 text-right font-medium">Estimadas</th>
          </tr>
        </thead>
        <tbody className="tabular-nums">
          {steps.map((step, index) => (
            <tr key={index} className="border-t border-line">
              <td
                className="whitespace-nowrap py-2 pr-3"
                style={{ paddingLeft: `${0.75 + Math.min(step.depth, 12)}rem` }}
              >
                {step.operation}
                {step.table && <span className="text-muted"> en {step.table}</span>}
                {step.index && <span className="text-muted"> con {step.index}</span>}
              </td>
              <td className="px-3 py-2 text-right">{number(step.ms)}</td>
              <td className="px-3 py-2 text-right">{number(step.rows)}</td>
              <td className="px-3 py-2 text-right">{number(step.estimated_rows)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function PlanPanel({ sql, question }: { sql: string; question: string }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [analysis, setAnalysis] = useState<PlanAnalysis | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function analyze() {
    setBusy(true);
    setError(null);
    try {
      setAnalysis(await analyzePlan(sql, question));
    } catch (failure) {
      setError(failure instanceof QueryError ? failure.message : "Ocurrió un error inesperado.");
    } finally {
      setBusy(false);
    }
  }

  function propose(indexSql: string) {
    proposalHandoff.send({ request: `Crear un índice para: ${question}`.slice(0, 500), sql: indexSql });
    router.push("/administrar");
  }

  return (
    <section className="mt-4" aria-label="Plan de ejecución">
      {!analysis && (
        <button type="button" disabled={busy} onClick={analyze} className="button-quiet">
          {busy ? "Analizando…" : "Analizar rendimiento"}
        </button>
      )}
      <div aria-live="polite">
        {error && <p className="mt-2 text-danger">{error}</p>}
        {analysis && (
          <>
            <h3 className="font-medium">Plan de ejecución: {number(analysis.total_ms)} ms</h3>
            <p className="mb-3 mt-1">{analysis.explanation}</p>
            <StepsTable steps={analysis.steps} />
            {analysis.index_sql && (
              <div className="mt-4">
                <h4 className="font-medium">Índice sugerido</h4>
                <pre className="my-2 overflow-x-auto rounded border border-line p-3 font-mono text-sm">
                  {analysis.index_sql}
                </pre>
                {analysis.can_propose && (
                  <button
                    type="button"
                    onClick={() => propose(analysis.index_sql!)}
                    className="button-quiet"
                  >
                    Llevar a aprobación
                  </button>
                )}
              </div>
            )}
          </>
        )}
      </div>
    </section>
  );
}
