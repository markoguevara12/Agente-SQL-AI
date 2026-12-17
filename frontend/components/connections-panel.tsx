"use client";

import { Pencil, Plus, Power } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { setAdminKey, useAdminKey } from "@/lib/admin-key";
import {
  checkConnection,
  messageOf,
  QueryError,
  readConnections,
  setConnectionActive,
  setConnectionMcp,
} from "@/lib/client";
import { ENGINES } from "@/lib/connections";
import type { ConnectionTest, SavedConnection } from "@/lib/types";
import { ConnectionForm, TestReport } from "./connection-form";
import { KeyForm } from "./key-form";

/** El mensaje del error, o null si el backend no acepta la clave: se vuelve a pedir. */
function failed(failure: unknown) {
  if (failure instanceof QueryError && failure.status === 401) {
    setAdminKey(null);
    return null;
  }
  return messageOf(failure);
}

function StatusPill({ active, result }: { active: boolean; result: ConnectionTest | null }) {
  if (!active) return <span className="status status-neutral">Desactivada</span>;
  if (!result) return <span className="status status-neutral">Revisando…</span>;
  if (result.ok) return <span className="status status-good">Conectada</span>;
  // Con una solución para proponer, la base respondió: el problema son los permisos
  return result.fix_sql ? (
    <span className="status status-wait">Revisar permisos</span>
  ) : (
    <span className="status status-bad">Sin conexión</span>
  );
}

function ConnectionCard({
  adminKey,
  connection,
  busy,
  onEdit,
  onActive,
  onMcp,
}: {
  adminKey: string;
  connection: SavedConnection;
  busy: boolean;
  onEdit: () => void;
  onActive: (active: boolean) => void;
  onMcp: (enabled: boolean) => void;
}) {
  const { name, active } = connection;
  const [result, setResult] = useState<ConnectionTest | null>(null);

  // Cada una por separado: un servidor apagado demora y no debe frenar a las demás
  useEffect(() => {
    if (!active) return;
    let current = true;
    checkConnection(adminKey, name)
      .catch((failure): ConnectionTest | null => {
        const message = failed(failure);
        return message ? { ok: false, message, excess: [], fix_sql: null, notice: null } : null;
      })
      .then((next) => {
        if (current) setResult(next);
      });
    return () => {
      current = false;
    };
  }, [adminKey, name, active]);

  return (
    <li className="card flex flex-col gap-3 p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="font-sans font-medium break-words">{connection.label}</h2>
          <p className="text-sm text-muted">{ENGINES[connection.engine].label}</p>
        </div>
        <StatusPill active={active} result={result} />
      </div>
      <div className="text-sm">
        <p className="font-mono text-[0.8125rem] [overflow-wrap:anywhere]">
          {connection.user}@<wbr />
          {connection.host}:{connection.port}
          <wbr />/{connection.database}
        </p>
        <p className="mt-1 text-muted">
          {connection.password_in === "env" ? "Contraseña en .env" : "Contraseña cifrada"}
          {connection.admin && " · permite el modo administrador"}
        </p>
      </div>
      {active && result && <TestReport result={result} />}
      {!active && (
        <p className="text-sm text-muted">No se puede consultar. Conserva sus reglas.</p>
      )}
      <div className="mt-auto flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-t border-line pt-3">
        <label className="flex items-center gap-2 py-1 text-sm">
          <input
            type="checkbox"
            disabled={busy || !active}
            checked={connection.mcp}
            onChange={(event) => onMcp(event.target.checked)}
            className="size-4"
          />
          Disponible por MCP
        </label>
        <div className="flex gap-2">
          <button type="button" disabled={busy} onClick={onEdit} className="button-quiet">
            <Pencil aria-hidden size={16} strokeWidth={1.75} />
            Editar
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => onActive(!active)}
            className="button-quiet"
          >
            <Power aria-hidden size={16} strokeWidth={1.75} />
            {active ? "Desactivar" : "Activar"}
          </button>
        </div>
      </div>
    </li>
  );
}

function Connections({ adminKey }: { adminKey: string }) {
  const router = useRouter();
  const [connections, setConnections] = useState<SavedConnection[] | null>(null);
  const [editing, setEditing] = useState<SavedConnection | "new" | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    readConnections(adminKey).then(setConnections, (failure) => setError(failed(failure)));
  }, [adminKey]);

  async function change(action: () => Promise<SavedConnection>) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const next = await action();
      setConnections((all) => all && all.map((c) => (c.name === next.name ? next : c)));
      router.refresh(); // el menú lista las bases activas
    } catch (failure) {
      setError(failed(failure));
    } finally {
      setBusy(false);
    }
  }

  function toggleMcp({ name, label }: SavedConnection, enabled: boolean) {
    const question =
      `¿Habilitar ${label} para MCP?\n\nEl asistente conectado va a poder consultarla, y las ` +
      "filas de los resultados le llegan a él y a su proveedor. Es solo lectura, con un tope de " +
      "200 filas por consulta.";
    if (enabled && !window.confirm(question)) return;
    change(() => setConnectionMcp(adminKey, name, enabled));
  }

  function toggleActive({ name, label, mcp }: SavedConnection, active: boolean) {
    const question =
      `¿Desactivar ${label}?\n\nDeja de aparecer en el menú` +
      (mcp ? " y se apaga su acceso por MCP" : "") +
      ". Sus reglas se conservan y la podés reactivar.";
    if (!active && !window.confirm(question)) return;
    change(() => setConnectionActive(adminKey, name, active));
  }

  function edit(target: SavedConnection | "new") {
    setError(null);
    setNotice(null);
    setEditing(target);
  }

  function handleSaved(saved: SavedConnection) {
    const isNew = !connections?.some((c) => c.name === saved.name);
    setConnections((all) =>
      isNew ? [...(all ?? []), saved] : all && all.map((c) => (c.name === saved.name ? saved : c)),
    );
    setNotice(
      saved.active
        ? `${saved.label} quedó guardada. Elegila en el menú para preguntarle o explorarla.`
        : `${saved.label} quedó guardada y sigue desactivada.`,
    );
    setEditing(null);
    router.refresh();
  }

  if (editing) {
    return (
      <ConnectionForm
        adminKey={adminKey}
        connection={editing === "new" ? null : editing}
        onSaved={handleSaved}
        onCancel={() => setEditing(null)}
        onFailure={failed}
      />
    );
  }

  return (
    <>
      <p className="prose-answer mb-5 text-muted">
        Las bases a las que les podés preguntar. Siempre con un usuario de solo lectura.
      </p>
      <button type="button" onClick={() => edit("new")} className="button-primary">
        <Plus aria-hidden size={16} strokeWidth={1.75} />
        Conectar base
      </button>
      <div aria-live="polite" className="mt-4 empty:hidden">
        {error && <p className="text-danger">{error}</p>}
        {notice && <p className="text-good">{notice}</p>}
      </div>
      {connections ? (
        <ul className="mt-5 grid grid-cols-[repeat(auto-fill,minmax(min(24rem,100%),1fr))] gap-4">
          {connections.map((connection) => (
            <ConnectionCard
              key={connection.name}
              adminKey={adminKey}
              connection={connection}
              busy={busy}
              onEdit={() => edit(connection)}
              onActive={(active) => toggleActive(connection, active)}
              onMcp={(enabled) => toggleMcp(connection, enabled)}
            />
          ))}
        </ul>
      ) : (
        !error && <p className="mt-5 text-muted">Cargando…</p>
      )}
    </>
  );
}

export function ConnectionsPanel() {
  const adminKey = useAdminKey();
  return adminKey ? <Connections adminKey={adminKey} /> : <KeyForm />;
}
