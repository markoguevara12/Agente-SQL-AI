export type Cell = string | number | boolean | null;

export type QueryResult = {
  sql: string;
  columns: string[];
  rows: Cell[][];
  truncated: boolean;
  duration_ms: number;
};
