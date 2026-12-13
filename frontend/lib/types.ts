/** Base conectada, según los perfiles del backend. */
export type Database = {
  name: string;
  label: string;
  engine: "postgresql" | "oracle" | "mysql" | "sqlserver";
  /** Su perfil permite el modo administrador. */
  admin: boolean;
};

export type Cell = string | number | boolean | null;

export type QueryResult = {
  sql: string;
  columns: string[];
  rows: Cell[][];
  truncated: boolean;
  duration_ms: number;
};

export type TableSchema = {
  name: string;
  comment: string | null;
  columns: { name: string; type: string; comment: string | null; primary_key: boolean }[];
};

export type Relation = {
  table: string;
  columns: string[];
  target_table: string;
  target_columns: string[];
  /** Deducida por nombres de columnas: no hay llave foránea declarada. */
  inferred: boolean;
};

export type DatabaseSchema = { tables: TableSchema[]; relations: Relation[] };

export type Explanation = { description: string; questions: string[] };

export type Proposal = {
  id: string;
  request: string;
  sql: string;
  kind: "lectura" | "datos" | "estructura" | "mantenimiento";
  tables: string[];
  /** Tablas que cambian solas por sus llaves foráneas. */
  cascades_to: string[];
  explanation: string | null;
  risk: string | null;
  /** Texto que hay que escribir para aprobar, si es destructiva. */
  confirmation: string | null;
  affected_rows: number | null;
  affected_exact: boolean;
  table_rows: number | null;
};

export type Execution = {
  affected_rows: number | null;
  duration_ms: number;
  result: QueryResult | null;
};

export type PlanStep = {
  depth: number;
  operation: string;
  table: string | null;
  index: string | null;
  rows: number;
  estimated_rows: number;
  ms: number;
};

export type PlanAnalysis = {
  explanation: string;
  total_ms: number;
  steps: PlanStep[];
  index_sql: string | null;
  can_propose: boolean;
};
