import type { Explanation, QueryResult } from "./types";

export class QueryError extends Error {
  readonly sql: string | null;

  constructor(message: string, sql: string | null = null) {
    super(message);
    this.sql = sql;
  }
}

async function post<T>(path: string, body: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new QueryError("No hay conexión con el servidor.");
  }
  const data = await response.json().catch(() => null);
  if (response.ok && data) return data;

  const detail = data?.detail;
  if (typeof detail === "string") throw new QueryError(detail);
  if (typeof detail?.message === "string") {
    throw new QueryError(detail.message, detail.sql ?? null);
  }
  throw new QueryError("No se pudo completar la consulta.");
}

export function askQuestion(
  question: string,
  previous: { question: string; sql: string } | null,
) {
  return post<QueryResult>("/api/ask", { question, previous });
}

export function executeSql(sql: string, question: string) {
  return post<QueryResult>("/api/execute", { sql, question });
}

export function explainTable(name: string) {
  return post<Explanation>(`/api/tables/${encodeURIComponent(name)}/explain`, {});
}
