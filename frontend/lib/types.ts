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
