import type {
  ConnectionDraft,
  ConnectionList,
  ConnectionTest,
  Database,
  DatabaseSchema,
  Execution,
  MultiResult,
  Explanation,
  PlanAnalysis,
  Proposal,
  QueryResult,
  RuleBook,
  RuleDraft,
  RuleProposal,
  SavedConnection,
} from "./types";
import { DATABASE_COOKIE } from "./database-cookie";

const ONE_YEAR = 60 * 60 * 24 * 365;

export class QueryError extends Error {
  readonly sql: string | null;
  readonly status: number | null;

  constructor(
    message: string,
    sql: string | null = null,
    status: number | null = null,
  ) {
    super(message);
    this.sql = sql;
    this.status = status;
  }
}

export const messageOf = (error: unknown) =>
  error instanceof QueryError ? error.message : "Ocurrió un error inesperado.";

function post<T>(path: string, body: unknown, adminKey?: string | null) {
  return send<T>("POST", path, body, adminKey);
}

async function send<T>(
  method: string,
  path: string,
  body?: unknown,
  adminKey?: string | null,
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
  if (typeof detail === "string")
    throw new QueryError(detail, null, response.status);
  if (typeof detail?.message === "string") {
    throw new QueryError(detail.message, detail.sql ?? null, response.status);
  }
  // Validación del backend: los mensajes propios llegan con este prefijo
  const invalid = Array.isArray(detail)
    ? detail.find((item) => item?.type === "value_error")
    : null;
  if (invalid) {
    throw new QueryError(
      invalid.msg.replace("Value error, ", ""),
      null,
      response.status,
    );
  }
  throw new QueryError(
    "No se pudo completar el pedido.",
    null,
    response.status,
  );
}

export function readSchema() {
  return send<DatabaseSchema>("GET", "/api/schema");
}

export function askQuestion(
  question: string,
  previous: { question: string; sql: string } | null,
) {
  return post<QueryResult | MultiResult | RuleProposal>("/api/ask", {
    question,
    previous,
  });
}

export function executeSql(sql: string, question: string) {
  return post<QueryResult>("/api/execute", { sql, question });
}

export function explainTable(name: string) {
  return post<Explanation>(
    `/api/tables/${encodeURIComponent(name)}/explain`,
    {},
  );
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

export function readAdminDatabases(key: string) {
  return send<Database[]>("GET", "/api/admin/databases", undefined, key);
}

const proposalPath = (base: string, rest = "") =>
  `/api/admin/proposals${rest}?base=${encodeURIComponent(base)}`;

export function createProposal(
  key: string,
  base: string,
  request: string,
  sql: string | null,
) {
  return post<Proposal>(proposalPath(base), { request, sql }, key);
}

export function approveProposal(
  key: string,
  base: string,
  id: string,
  approval: { approved_by: string; confirmation: string },
) {
  return post<Execution>(proposalPath(base, `/${id}/approve`), approval, key);
}

export function rejectProposal(key: string, base: string, id: string) {
  return post<void>(proposalPath(base, `/${id}/reject`), {}, key);
}

// Las conexiones de solo lectura no necesitan clave; las que pueden escribir, sí
type Key = string | null;
const CONNECTIONS = "/api/connections";
const connectionPath = (name: string) =>
  `${CONNECTIONS}/${encodeURIComponent(name)}`;

export function readConnections(key: Key) {
  return send<ConnectionList>("GET", CONNECTIONS, undefined, key);
}

/** Revisa una conexión guardada. */
export function checkConnection(key: Key, name: string) {
  return send<ConnectionTest>(
    "GET",
    `${connectionPath(name)}/status`,
    undefined,
    key,
  );
}

/** Prueba lo escrito sin guardarlo. Con nombre, puede usar la contraseña guardada. */
export function testConnection(
  key: Key,
  connection: ConnectionDraft,
  name: string | null,
) {
  return post<ConnectionTest>(`${CONNECTIONS}/test`, { connection, name }, key);
}

/** `adminOnly` acepta un usuario que puede escribir. Quien decide es el backend. */
export function saveConnection(
  key: Key,
  connection: ConnectionDraft,
  name: string | null,
  adminOnly: boolean,
) {
  const body = { ...connection, admin_only: adminOnly };
  return name
    ? send<SavedConnection>("PUT", connectionPath(name), body, key)
    : post<SavedConnection>(CONNECTIONS, body, key);
}

export function setConnectionActive(key: Key, name: string, on: boolean) {
  return send<SavedConnection>(
    "PUT",
    `${connectionPath(name)}/active`,
    { on },
    key,
  );
}

/** Encenderlo pide la clave; apagarlo, no. */
/**
 * Pasa a esa base y la recuerda en este navegador. El backend cierra las conexiones de las
 * demás, que quedan en pausa sin borrar nada. Después hay que recargar la página.
 */
export async function switchDatabase(name: string) {
  await post<Database>(`${connectionPath(name)}/use`, {});
  document.cookie = `${DATABASE_COOKIE}=${encodeURIComponent(name)}; path=/; max-age=${ONE_YEAR}; samesite=lax`;
}

export function setConnectionMcp(key: Key, name: string, on: boolean) {
  return send<SavedConnection>(
    "PUT",
    `${connectionPath(name)}/mcp`,
    { on },
    key,
  );
}
