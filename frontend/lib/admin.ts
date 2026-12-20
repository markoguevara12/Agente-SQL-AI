import type { Execution, Proposal } from "./types.ts";

function rows(count: number) {
  return `${count.toLocaleString("es-CR")} ${count === 1 ? "fila" : "filas"}`;
}

/** Qué va a pasar con las filas si se aprueba. */
export function describeImpact(proposal: Proposal): string {
  const { kind, affected_rows: affected, affected_exact: exact, table_rows: total } = proposal;
  if (kind === "lectura") return "Solo lee, no cambia nada";
  if (kind === "mantenimiento") return "No cambia los datos";
  if (affected === null) {
    return total === null ? "No cambia filas" : `No borra filas (la tabla tiene ${rows(total)})`;
  }
  if (!exact) return `Cerca de ${rows(affected)}, según la estimación de la base`;
  if (affected === 0) return "Ninguna fila cumple la condición";
  return total !== null && total !== affected
    ? `${rows(affected)} de ${total.toLocaleString("es-CR")}`
    : `${rows(affected)}, la tabla completa`;
}

export function describeExecution(execution: Execution): string {
  const done = describeDone(execution);
  return execution.reverted ? `${done} Los cambios se revirtieron.` : done;
}

function describeDone({ affected_rows, duration_ms, result }: Execution): string {
  const time = `${duration_ms.toLocaleString("es-CR")} ms`;
  if (result) {
    return `Devolvió ${rows(result.rows.length)} en ${time}.${
      result.truncated ? " Hay más: se muestran las primeras." : ""
    }`;
  }
  return affected_rows === null
    ? `Ejecutado en ${time}.`
    : `Ejecutado en ${time}: ${rows(affected_rows)}.`;
}
