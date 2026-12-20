import type { ConnectionDraft, Engine, SavedConnection } from "./types";

export const ENGINES: Record<Engine, { label: string; port: number; database: string }> = {
  postgresql: { label: "PostgreSQL", port: 5432, database: "Base" },
  oracle: { label: "Oracle", port: 1521, database: "Servicio" },
  mysql: { label: "MySQL", port: 3306, database: "Base" },
  sqlserver: { label: "SQL Server", port: 1433, database: "Base" },
};

export const EMPTY_CONNECTION: ConnectionDraft = {
  label: "",
  engine: "postgresql",
  host: "",
  port: ENGINES.postgresql.port,
  database: "",
  schema: null,
  user: "",
  password: "",
  currency: null,
  unencrypted: false,
};

export function toDraft(connection: SavedConnection): ConnectionDraft {
  const { label, engine, host, port, database, schema, user, currency, unencrypted } = connection;
  return { label, engine, host, port, database, schema, user, currency, unencrypted, password: "" };
}

const LOCAL_HOSTS = new Set(["127.0.0.1", "localhost", "::1"]);

/** Fuera de esta máquina, PostgreSQL, MySQL y SQL Server exigen cifrado salvo que se acepte. */
export const canSkipEncryption = ({ engine, host }: ConnectionDraft) =>
  engine !== "oracle" && host.trim() !== "" && !LOCAL_HOSTS.has(host.trim().toLowerCase());

export const hasSchema = (engine: Engine) => engine === "postgresql" || engine === "oracle";

/** Cambia el puerto junto con el motor, salvo que se haya escrito uno propio. */
export function withEngine(draft: ConnectionDraft, engine: Engine): ConnectionDraft {
  const usual = draft.port === ENGINES[draft.engine].port;
  return {
    ...draft,
    engine,
    port: usual ? ENGINES[engine].port : draft.port,
    schema: hasSchema(engine) ? draft.schema : null,
  };
}

/** La contraseña guardada solo sirve para el mismo servidor y usuario. El backend lo exige. */
export function needsPassword(draft: ConnectionDraft, saved: SavedConnection | null) {
  return (
    !saved ||
    draft.engine !== saved.engine ||
    draft.host.trim() !== saved.host ||
    draft.port !== saved.port ||
    draft.user.trim() !== saved.user
  );
}
