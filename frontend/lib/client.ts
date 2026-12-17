import type {
  ConnectionDraft,
  ConnectionTest,
  DatabaseSchema,
  Execution,
  Explanation,
  PlanAnalysis,
  Proposal,
  QueryResult,
  RuleBook,
  RuleDraft,
  RuleProposal,
  SavedConnection,
} from "./types";

export class QueryError extends Error {
  readonly sql: string | null;
  readonly status: number | null;

  constructor(message: string, sql: string | null = null, status: number | null = null) {
    super(message);
    this.sql = sql;
    this.status = status;
  }
}

export const messageOf = (error: unknown) =>
  error instanceof QueryError ? error.message : "Ocurrió un error inesperado.";

function post<T>(path: string, body: unknown, adminKey?: string) {
  return send<T>("POST", path, body, adminKey);
}

async function send<T>(
  method: string,
  path: string,
  body?: unknown,
  adminKey?: string,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      method,
      headers: {
        "Content-Type": "application/json",
        ...(adminKey && { "X-Admin-Key": adminKey }),
      },
      body: JSON.stringify(body),
    });
  } catch {
    throw new QueryError("No hay conexión con el servidor.");
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (response.ok && data) return data;

  const detail = data?.detail;
  if (typeof detail === "string") throw new QueryError(detail, null, response.status);
  if (typeof detail?.message === "string") {
    throw new QueryError(detail.message, detail.sql ?? null, response.status);
  }
  // Validación del backend: los mensajes propios llegan con este prefijo
  const invalid = Array.isArray(detail) ? detail.find((item) => item?.type === "value_error") : null;
  if (invalid) {
    throw new QueryError(invalid.msg.replace("Value error, ", ""), null, response.status);
  }
  throw new QueryError("No se pudo completar el pedido.", null, response.status);
}

export function readSchema() {
  return send<DatabaseSchema>("GET", "/api/schema");
}

export function askQuestion(
  question: string,
  previous: { question: string; sql: string } | null,
) {
  return post<QueryResult | RuleProposal>("/api/ask", { question, previous });
}

export function executeSql(sql: string, question: string) {
  return post<QueryResult>("/api/execute", { sql, question });
}

export function explainTable(name: string) {
  return post<Explanation>(`/api/tables/${encodeURIComponent(name)}/explain`, {});
}

export function analyzePlan(sql: string, question: string) {
  return post<PlanAnalysis>("/api/plan", { sql, question });
}

export function saveRule(rule: RuleDraft) {
  return post<RuleBook>("/api/rules", rule);
}

export function deleteRule(id: number) {
  return send<RuleBook>("DELETE", `/api/rules/${id}`);
}

export function updateGroup(id: number, name: string, patterns: string[]) {
  return send<RuleBook>("PUT", `/api/groups/${id}`, { name, patterns });
}

export function deleteGroup(id: number) {
  return send<RuleBook>("DELETE", `/api/groups/${id}`);
}

export function checkAdminKey(key: string) {
  return post<{ enabled: boolean }>("/api/admin/session", {}, key);
}

export function createProposal(key: string, request: string, sql: string | null) {
  return post<Proposal>("/api/admin/proposals", { request, sql }, key);
}

export function approveProposal(
  key: string,
  id: string,
  approval: { approved_by: string; confirmation: string },
) {
  return post<Execution>(`/api/admin/proposals/${id}/approve`, approval, key);
}

export function rejectProposal(key: string, id: string) {
  return post<void>(`/api/admin/proposals/${id}/reject`, {}, key);
}

const CONNECTIONS = "/api/admin/connections";
const connectionPath = (name: string) => `${CONNECTIONS}/${encodeURIComponent(name)}`;

export function readConnections(key: string) {
  return send<SavedConnection[]>("GET", CONNECTIONS, undefined, key);
}

/** Revisa una conexión guardada. */
export function checkConnection(key: string, name: string) {
  return send<ConnectionTest>("GET", `${connectionPath(name)}/status`, undefined, key);
}

/** Prueba lo escrito sin guardarlo. Con nombre, puede usar la contraseña guardada. */
export function testConnection(key: string, connection: ConnectionDraft, name: string | null) {
  return post<ConnectionTest>(`${CONNECTIONS}/test`, { connection, name }, key);
}

export function saveConnection(key: string, connection: ConnectionDraft, name: string | null) {
  return name
    ? send<SavedConnection>("PUT", connectionPath(name), connection, key)
    : post<SavedConnection>(CONNECTIONS, connection, key);
}

export function setConnectionActive(key: string, name: string, on: boolean) {
  return send<SavedConnection>("PUT", `${connectionPath(name)}/active`, { on }, key);
}

export function setConnectionMcp(key: string, name: string, on: boolean) {
  return send<SavedConnection>("PUT", `${connectionPath(name)}/mcp`, { on }, key);
}
