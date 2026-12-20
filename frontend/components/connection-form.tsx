"use client";

import { useId, useState, type FormEvent, type ReactNode } from "react";
import { setAdminKey } from "@/lib/admin-key";
import { messageOf, QueryError, saveConnection, testConnection } from "@/lib/client";
import {
  canSkipEncryption,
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
      <p className={result.ok ? "text-good" : result.admin_only ? "status-wait" : "text-danger"}>
        {result.message}
      </p>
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
  adminEnabled,
  demo,
  connection,
  onSaved,
  onCancel,
}: {
  adminKey: string | null;
  adminEnabled: boolean;
  /** Versión pública: se ve, pero no prueba ni guarda. */
  demo: boolean;
  /** La que se edita, o null si es nueva. */
  connection: SavedConnection | null;
  onSaved: (connection: SavedConnection) => void;
  onCancel: () => void;
}) {
  const [draft, setDraft] = useState(connection ? toDraft(connection) : EMPTY_CONNECTION);
  const [busy, setBusy] = useState<"test" | "save" | null>(null);
  const [test, setTest] = useState<ConnectionTest | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [typedKey, setTypedKey] = useState("");

  const name = connection?.name ?? null;
  const passwordRequired = needsPassword(draft, connection);
  // El modo administrador usa esta base con otra contraseña: no puede cambiar de destino
  const fixed = connection?.admin ?? false;
  // Un usuario que puede escribir solo se acepta para administrar, y con la clave
  const forAdmin = (test?.admin_only ?? false) && adminEnabled && !fixed;
  const ready = (test?.ok ?? false) || forAdmin;

  function change(next: Partial<ConnectionDraft>) {
    setDraft({ ...draft, ...next });
    setTest(null); // lo probado ya no es lo que está escrito
    setError(null);
  }

  // Primero se prueba. Con la prueba aprobada, el mismo botón guarda
  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const key = adminKey ?? (typedKey || null);
    setBusy(ready ? "save" : "test");
    setError(null);
    try {
      if (ready) {
        const saved = await saveConnection(key, draft, name, forAdmin);
        if (forAdmin) setAdminKey(key);
        onSaved(saved);
        return;
      }
      setTest(await testConnection(key, draft, name));
    } catch (failure) {
      if (failure instanceof QueryError && failure.status === 401) {
        setAdminKey(null); // se vuelve a pedir acá mismo, sin perder la prueba
        setTypedKey("");
      } else {
        setTest(null);
      }
      setError(messageOf(failure));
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
        {canSkipEncryption(draft) && (
          <div className="sm:col-span-6">
            <label className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                checked={draft.unencrypted}
                onChange={(event) => change({ unencrypted: event.target.checked })}
                className="mt-0.5 size-4 shrink-0"
              />
              <span>
                Acepto conectar sin cifrar
                <span className="block text-xs text-muted">
                  {draft.engine === "sqlserver"
                    ? "Acepta el certificado del servidor sin verificarlo. Solo en una red de confianza."
                    : "Si el servidor no ofrece cifrado, la contraseña y los resultados viajan legibles. Solo en una red de confianza."}
                </span>
              </span>
            </label>
          </div>
        )}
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
        {!busy && test?.admin_only && (
          <p className="mt-3 text-sm">
            {fixed
              ? "Esta base ya permite administrar con otro usuario. Para las consultas tiene que quedar uno de solo lectura."
              : adminEnabled
                ? "Se puede guardar solo para el modo administrador: no va a aparecer en Preguntar, Explorar, Reglas ni MCP, y cada cambio va a pedir tu aprobación."
                : "Solo se puede usar en el modo administrador, que está desactivado. Para activarlo, poné ADMIN_ENABLED=true y una ADMIN_KEY en el archivo .env, y reiniciá el backend."}
          </p>
        )}
      </div>

      {forAdmin && !adminKey && (
        <div className="mt-4 max-w-sm">
          <label htmlFor="connection-admin-key" className="mb-1 block text-sm">
            Clave de administrador
          </label>
          <input
            id="connection-admin-key"
            type="password"
            autoComplete="off"
            required
            disabled={busy !== null}
            value={typedKey}
            onChange={(event) => setTypedKey(event.target.value)}
            className="field"
          />
        </div>
      )}
      {demo && <p className="mt-4 text-sm text-muted">Disponible en la versión local.</p>}

      <div className="mt-4 flex flex-wrap gap-2">
        <button type="submit" disabled={demo || busy !== null} className="button-primary">
          {forAdmin ? "Guardar solo para administrar" : ready ? "Guardar" : "Probar conexión"}
        </button>
        {demo && (
          <button type="button" disabled className="button-primary">
            Guardar
          </button>
        )}
        <button type="button" disabled={busy !== null} onClick={onCancel} className="button-quiet">
          Cancelar
        </button>
      </div>
    </form>
  );
}
