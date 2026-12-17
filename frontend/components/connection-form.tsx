"use client";

import { useId, useState, type FormEvent, type ReactNode } from "react";
import { saveConnection, testConnection } from "@/lib/client";
import {
  EMPTY_CONNECTION,
  ENGINES,
  hasSchema,
  needsPassword,
  toDraft,
  withEngine,
} from "@/lib/connections";
import type { ConnectionDraft, ConnectionTest, Engine, SavedConnection } from "@/lib/types";
import { SqlCode } from "./sql-code";

const CURRENCIES = { CRC: "Colones (₡)", USD: "Dólares ($)", EUR: "Euros (€)" };

function Field({
  label,
  hint,
  className,
  children,
}: {
  label: string;
  hint?: string;
  className: string;
  children: (id: string) => ReactNode;
}) {
  const id = useId();
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1 block text-sm">
        {label}
      </label>
      {children(id)}
      {hint && <p className="mt-1 text-xs text-muted">{hint}</p>}
    </div>
  );
}

/** Lo que encontró la prueba y, si sobran permisos, cómo corregirlo. */
export function TestReport({ result }: { result: ConnectionTest }) {
  return (
    <div className="text-sm">
      <p className={result.ok ? "text-good" : "text-danger"}>{result.message}</p>
      {result.notice && <p className="mt-1 text-muted">{result.notice}</p>}
      {result.excess.length > 0 && (
        <ul className="mt-2 list-disc space-y-1 pl-5">
          {result.excess.map((item) => (
            <li key={item} className="break-words">
              {item}
            </li>
          ))}
        </ul>
      )}
      {result.fix_sql && (
        <details className="mt-2">
          <summary className="link">Cómo crear un usuario de solo lectura</summary>
          <SqlCode sql={result.fix_sql} />
        </details>
      )}
    </div>
  );
}

export function ConnectionForm({
  adminKey,
  connection,
  onSaved,
  onCancel,
  onFailure,
}: {
  adminKey: string;
  /** La que se edita, o null si es nueva. */
  connection: SavedConnection | null;
  onSaved: (connection: SavedConnection) => void;
  onCancel: () => void;
  /** Devuelve el mensaje, o null si hay que volver a pedir la clave de administrador. */
  onFailure: (failure: unknown) => string | null;
}) {
  const [draft, setDraft] = useState(connection ? toDraft(connection) : EMPTY_CONNECTION);
  const [busy, setBusy] = useState<"test" | "save" | null>(null);
  const [test, setTest] = useState<ConnectionTest | null>(null);
  const [error, setError] = useState<string | null>(null);

  const name = connection?.name ?? null;
  const passwordRequired = needsPassword(draft, connection);
  // El modo administrador usa esta base con otra contraseña: no puede cambiar de destino
  const fixed = connection?.admin ?? false;

  function change(next: Partial<ConnectionDraft>) {
    setDraft({ ...draft, ...next });
    setTest(null); // lo probado ya no es lo que está escrito
    setError(null);
  }

  // Primero se prueba. Con la prueba aprobada, el mismo botón guarda
  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const tested = test?.ok ?? false;
    setBusy(tested ? "save" : "test");
    setError(null);
    try {
      if (tested) {
        onSaved(await saveConnection(adminKey, draft, name));
        return;
      }
      setTest(await testConnection(adminKey, draft, name));
    } catch (failure) {
      setTest(null);
      setError(onFailure(failure));
    }
    setBusy(null);
  }

  return (
    <form onSubmit={handleSubmit} className="card appear mt-6 max-w-2xl p-5">
      <h2 className="mb-4 text-xl font-medium">
        {connection ? `Editar ${connection.label}` : "Conectar una base"}
      </h2>
      <fieldset disabled={busy !== null} className="grid min-w-0 gap-4 sm:grid-cols-6">
        <Field label="Nombre" hint="Como la vas a ver en el menú." className="sm:col-span-3">
          {(id) => (
            <input
              id={id}
              required
              maxLength={80}
              autoComplete="off"
              placeholder="Ventas"
              value={draft.label}
              onChange={(event) => change({ label: event.target.value })}
              className="field"
            />
          )}
        </Field>
        <Field label="Motor" className="sm:col-span-3">
          {(id) => (
            <select
              id={id}
              disabled={fixed}
              value={draft.engine}
              onChange={(event) => change(withEngine(draft, event.target.value as Engine))}
              className="field"
            >
              {Object.entries(ENGINES).map(([engine, { label }]) => (
                <option key={engine} value={engine}>
                  {label}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label="Servidor" className="sm:col-span-4">
          {(id) => (
            <input
              id={id}
              required
              disabled={fixed}
              maxLength={255}
              autoComplete="off"
              spellCheck={false}
              placeholder="db.empresa.com"
              value={draft.host}
              onChange={(event) => change({ host: event.target.value })}
              className="field"
            />
          )}
        </Field>
        <Field label="Puerto" className="sm:col-span-2">
          {(id) => (
            <input
              id={id}
              type="number"
              required
              disabled={fixed}
              min={1}
              max={65535}
              value={draft.port || ""}
              onChange={(event) => change({ port: Number(event.target.value) })}
              className="field"
            />
          )}
        </Field>
        <Field
          label={ENGINES[draft.engine].database}
          className={hasSchema(draft.engine) ? "sm:col-span-3" : "sm:col-span-6"}
        >
          {(id) => (
            <input
              id={id}
              required
              disabled={fixed}
              maxLength={128}
              autoComplete="off"
              spellCheck={false}
              value={draft.database}
              onChange={(event) => change({ database: event.target.value })}
              className="field"
            />
          )}
        </Field>
        {hasSchema(draft.engine) && (
          <Field
            label="Esquema (opcional)"
            hint={
              draft.engine === "oracle"
                ? "El dueño de las tablas, si es otro usuario."
                : "Si está vacío, se usa public."
            }
            className="sm:col-span-3"
          >
            {(id) => (
              <input
                id={id}
                maxLength={128}
                autoComplete="off"
                spellCheck={false}
                value={draft.schema ?? ""}
                onChange={(event) => change({ schema: event.target.value || null })}
                className="field"
              />
            )}
          </Field>
        )}
        <Field label="Usuario" hint="Uno de solo lectura." className="sm:col-span-3">
          {(id) => (
            <input
              id={id}
              required
              maxLength={128}
              autoComplete="off"
              spellCheck={false}
              value={draft.user}
              onChange={(event) => change({ user: event.target.value })}
              className="field"
            />
          )}
        </Field>
        <Field
          label="Contraseña"
          hint={
            !connection
              ? "Se guarda cifrada y no se vuelve a mostrar."
              : passwordRequired
                ? "Cambió el servidor o el usuario: escribila de nuevo."
                : "Vacía, se conserva la actual."
          }
          className="sm:col-span-3"
        >
          {(id) => (
            <input
              id={id}
              type="password"
              required={passwordRequired}
              maxLength={200}
              autoComplete="new-password"
              value={draft.password}
              onChange={(event) => change({ password: event.target.value })}
              className="field"
            />
          )}
        </Field>
        <Field label="Moneda de los montos" className="sm:col-span-3">
          {(id) => (
            <select
              id={id}
              value={draft.currency ?? ""}
              onChange={(event) => change({ currency: event.target.value || null })}
              className="field"
            >
              <option value="">Sin símbolo</option>
              {Object.entries(CURRENCIES).map(([code, label]) => (
                <option key={code} value={code}>
                  {label}
                </option>
              ))}
              {draft.currency && !(draft.currency in CURRENCIES) && (
                <option value={draft.currency}>{draft.currency}</option>
              )}
            </select>
          )}
        </Field>
      </fieldset>
      {fixed && (
        <p className="mt-4 text-sm text-muted">
          Esta base permite el modo administrador: su motor, servidor, puerto y base no se cambian
          desde acá.
        </p>
      )}

      <div aria-live="polite" className="mt-4 empty:hidden">
        {busy === "test" && <p className="text-sm text-muted">Probando la conexión…</p>}
        {busy === "save" && <p className="text-sm text-muted">Guardando y leyendo el esquema…</p>}
        {!busy && error && <p className="text-sm text-danger">{error}</p>}
        {!busy && test && <TestReport result={test} />}
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        <button type="submit" disabled={busy !== null} className="button-primary">
          {test?.ok ? "Guardar" : "Probar conexión"}
        </button>
        <button type="button" disabled={busy !== null} onClick={onCancel} className="button-quiet">
          Cancelar
        </button>
      </div>
    </form>
  );
}
