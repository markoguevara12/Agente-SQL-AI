export type Engine = "postgresql" | "oracle" | "mysql" | "sqlserver";

/** Base conectada, según los perfiles del backend. */
export type Database = {
  name: string;
  label: string;
  engine: Engine;
  /** Su perfil permite el modo administrador. */
  admin: boolean;
};

/** Perfil completo, para la pantalla Conexiones. La contraseña nunca sale del backend. */
export type SavedConnection = Database & {
  host: string;
  port: number;
  database: string;
  schema: string | null;
  user: string;
  currency: string | null;
  password_in: "env" | "encrypted";
  active: boolean;
  mcp: boolean;
  /** Su usuario puede escribir: no aparece en el modo consulta. */
  admin_only: boolean;
  /** Fuera de esta máquina, acepta conectar sin cifrar. */
  unencrypted: boolean;
  /** Qué puede ver alguien en la red, si la conexión no va cifrada. */
  network_risk: string | null;
  /** Al guardar: quedó guardada, pero no se pudo leer su esquema. */
  warning?: string | null;
};

export type ConnectionList = {
  /** Versión pública: se ve, pero no prueba ni guarda. */
  demo: boolean;
  admin_enabled: boolean;
  /** Las de administrador solo vienen con la clave. */
  connections: SavedConnection[];
};

export type ConnectionDraft = Pick<
  SavedConnection,
  | "label"
  | "engine"
  | "host"
  | "port"
  | "database"
  | "schema"
  | "user"
  | "currency"
  | "unencrypted"
> & {
  /** Vacía al editar: se conserva la guardada. */
  password: string;
};

export type ConnectionTest = {
  /** Sirve para el modo consulta. */
  ok: boolean;
  /** Puede escribir: solo sirve para el modo administrador. */
  admin_only: boolean;
  message: string;
  /** Permisos que le sobran al usuario. */
  excess: string[];
  /** Ejemplo para crear un usuario correcto, si el problema son los permisos. */
  fix_sql: string | null;
  notice: string | null;
};

export type RuleType = "stock_minimo" | "cliente_inactivo" | "venta_grande";

export type Group = {
  id: number;
  name: string;
  /** Códigos exactos, o prefijos terminados en asterisco. */
  patterns: string[];
  /** Cuántos productos de la base entran; null si no se pudieron contar. */
  products?: number | null;
};

/** Sin grupo ni código, vale para toda la base. */
export type Rule = {
  id: number;
  type: RuleType;
  value: number;
  group_id: number | null;
  code: string | null;
};

export type RuleBook = { groups: Group[]; rules: Rule[] };

export type RuleDraft = {
  type: RuleType;
  value: number | null;
  group: string | null;
  code: string | null;
  /** Solo para crear el grupo junto con la regla. */
  patterns: string[];
};

/** Regla dictada en el chat, todavía sin guardar. */
export type RuleProposal = { rule: RuleDraft; book: RuleBook };

export type Cell = string | number | boolean | null;

/** Lo decide el backend, que conoce el tipo de cada columna. */
export type ColumnFormat =
  "text" | "label" | "percent" | "money" | "integer" | "decimal";

/** Cifra clave, ya con su formato. */
export type Kpi = {
  label: string;
  text: string;
  /** La cifra sin formato, para abreviarla donde no entra. */
  value: number | null;
  detail: string | null;
  /** `good` dice si el cambio conviene: que suba un costo, no. */
  trend: { direction: "up" | "down" | "flat"; good: boolean | null } | null;
  spark: number[];
};

/** Una consulta de una pregunta de varias partes, sin ejecutar todavía. */
export type PartSql = { title: string | null; sql: string };

/** Una pregunta de varias partes: cada una con su resultado, o el motivo si falló. */
export type QueryPart = PartSql & {
  result: QueryResult | null;
  error: string | null;
};

export type MultiResult = { parts: QueryPart[] };

export type QueryResult = {
  sql: string;
  columns: string[];
  rows: Cell[][];
  truncated: boolean;
  duration_ms: number;
  /** Uno por columna, para mostrar. El CSV conserva los nombres originales. */
  titles: string[];
  formats: ColumnFormat[];
  /** Símbolo de los montos, si la base tiene una moneda definida. */
  currency: string | null;
  /** La respuesta en una frase. */
  summary: string;
  /** Por columna: si sus valores se pueden sumar. */
  additive: boolean[];
  /** Las filas son todas las partes del total: ningún tope dejó otras afuera. */
  complete: boolean;
  /** Por columna, las cifras clave de esa medida. */
  kpis: Kpi[][];
  /** Filas del resultado completo, sin el tope. Sale de una consulta aparte. */
  total_rows?: number | null;
  /** Con muchas categorías: las más grandes y el resto en «Otros», agrupado por la base. */
  chart?: { columns: string[]; rows: Cell[][]; others: boolean } | null;
};

export type TableSchema = {
  name: string;
  comment: string | null;
  columns: {
    name: string;
    type: string;
    comment: string | null;
    primary_key: boolean;
  }[];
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
  /** En la demo, lo que no se puede revertir queda solo como propuesta. */
  can_run?: boolean;
};

export type Execution = {
  affected_rows: number | null;
  duration_ms: number;
  result: QueryResult | null;
  /** La demo: se ejecutó y se deshizo. */
  reverted?: boolean;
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
