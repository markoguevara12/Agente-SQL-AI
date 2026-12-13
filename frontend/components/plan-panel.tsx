"use client";

import { Gauge } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { analyzePlan, QueryError } from "@/lib/client";
import { proposalHandoff } from "@/lib/handoff";
import type { PlanAnalysis, PlanStep } from "@/lib/types";
import { SqlCode } from "./sql-code";

const number = (value: number) => value.toLocaleString("es-CR", { maximumFractionDigits: 1 });

function StepsTable({ steps }: { steps: PlanStep[] }) {
  return (
    <div
      className="card max-h-96 overflow-auto"
      tabIndex={0}
      role="region"
      aria-label="Pasos del plan"
    >
      <table className="data-table">
        <thead>
          <tr>
            <th scope="col">Paso</th>
            <th scope="col" className="whitespace-nowrap text-right">
              Acumulado (ms)
            </th>
            <th scope="col" className="text-right">Filas</th>
            <th scope="col" className="text-right">Estimadas</th>
          </tr>
        </thead>
        <tbody className="tabular-nums">
          {steps.map((step, index) => (
            <tr key={index}>
              <td
                className="whitespace-nowrap"
                style={{ paddingLeft: `${1 + Math.min(step.depth, 12)}rem` }}
              >
                {step.operation}
                {step.table && <span className="text-muted"> en {step.table}</span>}
                {step.index && <span className="text-muted"> con {step.index}</span>}
              </td>
              <td className="text-right">{number(step.ms)}</td>
              <td className="text-right">{number(step.rows)}</td>
              <td className="text-right">{number(step.estimated_rows)}</td>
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
          <Gauge aria-hidden size={16} strokeWidth={1.75} />
          {busy ? "Analizando…" : "Analizar rendimiento"}
        </button>
      )}
      <div aria-live="polite">
        {error && <p className="mt-2 text-danger">{error}</p>}
        {analysis && (
          <>
            <h3 className="font-medium">Plan de ejecución: {number(analysis.total_ms)} ms</h3>
            <p className="prose-answer mb-3 mt-1">{analysis.explanation}</p>
            <StepsTable steps={analysis.steps} />
            {analysis.index_sql && (
              <div className="mt-4">
                <h4 className="font-medium">Índice sugerido</h4>
                <SqlCode sql={analysis.index_sql} />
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
