"use client";

import { ArrowRightLeft, KeyRound, Lock, Pencil, Plus, Power } from "lucide-react";
import { useRouter } from "next/navigation";
import { Suspense, useEffect, useEffectEvent, useRef, useState } from "react";
import { setAdminKey, useAdminKey } from "@/lib/admin-key";
import {
  checkConnection,
  messageOf,
  QueryError,
  readConnections,
  setConnectionActive,
  setConnectionMcp,
  switchDatabase,
} from "@/lib/client";
import { ENGINES } from "@/lib/connections";
import { onNewConnection } from "@/lib/shell";
import type {
  ConnectionList,
  ConnectionTest,
  SavedConnection,
} from "@/lib/types";
import { ConnectionForm, TestReport } from "./connection-form";
import { ConnectInDemo } from "./demo-notice";
import { KeyForm } from "./key-form";
import { useConnection } from "./shell";

/** El mensaje del error. Si el backend ya no acepta la clave, la olvida. */
function failed(failure: unknown) {
  if (failure instanceof QueryError && failure.status === 401)
    setAdminKey(null);
  return messageOf(failure);
}

/** Una base de administrador puede escribir: ahí es lo esperado. */
const isHealthy = (connection: SavedConnection, result: ConnectionTest) =>
  result.ok || (connection.admin_only && result.admin_only);

function StatusPill({
  connection,
  result,
}: {
  connection: SavedConnection;
  result: ConnectionTest | null;
}) {
  if (!connection.active)
    return <span className="status status-neutral">Desactivada</span>;
  if (!result) return <span className="status status-neutral">Revisando…</span>;
  if (isHealthy(connection, result))
    return <span className="status status-good">Conectada</span>;
  // Con una solución para proponer, la base respondió: el problema son los permisos
  return result.fix_sql ? (
    <span className="status status-wait">Revisar permisos</span>
  ) : (
    <span className="status status-bad">Sin conexión</span>
  );
}

/** «Usar» pasa la app a esa base. La que está en uso lo dice. */
function UseButton({
  name,
  busy,
  onUse,
}: {
  name: string;
  busy: boolean;
  onUse: () => void;
}) {
  const { current } = useConnection();
  if (current?.name === name)
    return <span className="status status-good">En uso</span>;
  return (
    <button
      type="button"
      disabled={busy}
      onClick={onUse}
      className="button-quiet"
    >
      <ArrowRightLeft aria-hidden size={16} strokeWidth={1.75} />
      Usar
    </button>
  );
}

function ConnectionCard({
  adminKey,
  demo,
  connection,
  busy,
  onEdit,
  onActive,
  onMcp,
  onUse,
}: {
  adminKey: string | null;
  demo: boolean;
  connection: SavedConnection;
  busy: boolean;
  onEdit: () => void;
  onActive: (active: boolean) => void;
  onMcp: (enabled: boolean) => void;
  onUse: () => void;
}) {
  const { name, active } = connection;
  const [result, setResult] = useState<ConnectionTest | null>(null);

  // Cada una por separado: un servidor apagado demora y no debe frenar a las demás
  useEffect(() => {
    if (!active || demo) return;
    let current = true;
    checkConnection(adminKey, name)
      .catch((failure): ConnectionTest => ({
        ok: false,
        admin_only: false,
        message: failed(failure),
        excess: [],
        fix_sql: null,
        notice: null,
      }))
      .then((next) => {
        if (current) setResult(next);
      });
    return () => {
      current = false;
    };
  }, [adminKey, name, active, demo]);

  return (
    <li className="card flex flex-col gap-3 p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="font-sans font-medium break-words">
            {connection.label}
          </h2>
          <p className="text-sm text-muted">
            {ENGINES[connection.engine].label}
          </p>
        </div>
        {!demo && <StatusPill connection={connection} result={result} />}
      </div>
      {connection.network_risk && (
        <p role="note" className="text-sm text-danger">
          {connection.network_risk}
        </p>
      )}
      {connection.admin_only && (
        <p className="text-sm">
          <span className="status status-wait">Solo administrador</span>
        </p>
      )}
      {!demo && (
        <div className="text-sm">
          <p className="font-mono text-[0.8125rem] [overflow-wrap:anywhere]">
            {connection.user}@<wbr />
            {connection.host}:{connection.port}
            <wbr />/{connection.database}
          </p>
          <p className="mt-1 text-muted">
            {connection.password_in === "env"
              ? "Contraseña en .env"
              : "Contraseña cifrada"}
            {connection.admin && " · permite el modo administrador"}
          </p>
        </div>
      )}
      {active && result && !isHealthy(connection, result) && (
        <TestReport result={result} />
      )}
      {active && result && isHealthy(connection, result) && (
        <p className="text-sm text-good">{result.message}</p>
      )}
      {active && result?.admin_only && !connection.admin_only && (
        <p className="text-sm">
          Ahora puede escribir. Corregí sus permisos, o editala para dejarla
          solo para administrar.
        </p>
      )}
      {!active && (
        <p className="text-sm text-muted">
          No se puede usar. Conserva sus reglas.
        </p>
      )}
      <div className="mt-auto flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-t border-line pt-3">
        {connection.admin_only ? (
          <p className="py-1 text-sm text-muted">Sin acceso por MCP</p>
        ) : (
          <label className="flex items-center gap-2 py-1 text-sm">
            <input
              type="checkbox"
              disabled={busy || demo || !active}
              checked={connection.mcp}
              onChange={(event) => onMcp(event.target.checked)}
              className="size-4"
            />
            Acceso por MCP
            <span className={connection.mcp ? "text-good" : "text-muted"}>
              · {connection.mcp ? "encendido" : "apagado"}
            </span>
          </label>
        )}
        <div className="flex flex-wrap gap-2">
          {active &&
            !connection.admin_only &&
            (demo || (result && isHealthy(connection, result))) && (
              <Suspense>
                <UseButton name={name} busy={busy} onUse={onUse} />
              </Suspense>
            )}
          <button
            type="button"
            disabled={busy || demo}
            onClick={onEdit}
            className="button-quiet"
          >
            <Pencil aria-hidden size={16} strokeWidth={1.75} />
            Editar
          </button>
          <button
            type="button"
            disabled={busy || demo}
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

/** Algo que espera la clave de administrador. */
type Locked = { reason: string; run?: (key: string) => void };

export function ConnectionsPanel() {
  const router = useRouter();
  const adminKey = useAdminKey();
  const [list, setList] = useState<ConnectionList | null>(null);
  const [locked, setLocked] = useState<Locked | null>(null);
  const [editing, setEditing] = useState<SavedConnection | "new" | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [demoNotice, setDemoNotice] = useState(false);
  // Si es la demo se sabe con la lista: un pedido anterior espera a que llegue
  const loaded = useRef<ConnectionList | null>(null);
  const pendingNew = useRef(false);

  /** En la demo no se abre el formulario: un aviso explica dónde está la función. */
  function openNew(current: ConnectionList | null) {
    if (current?.demo) setDemoNotice(true);
    else edit("new");
  }

  function requestNew() {
    if (loaded.current) openNew(loaded.current);
    else pendingNew.current = true;
  }

  // Si se pidió antes de que llegara la lista, se resuelve con ella (o sin ella, si falló)
  const settleNew = useEffectEvent((current: ConnectionList | null) => {
    if (!pendingNew.current) return;
    pendingNew.current = false;
    openNew(current);
  });

  // «Conectar otra base», desde el menú de bases
  const newRequested = useEffectEvent(requestNew);
  useEffect(() => onNewConnection(() => newRequested()), []);

  useEffect(() => {
    // Con la clave, la lista suma las bases que pueden escribir
    readConnections(adminKey).then(
      (current) => {
        loaded.current = current;
        setList(current);
        settleNew(current);
      },
      (failure) => {
        setError(failed(failure));
        settleNew(null);
      },
    );
  }, [adminKey]);

  /** Reemplaza una conexión de la lista, o la agrega. */
  function put(next: SavedConnection) {
    setList((current) => {
      if (!current) return current;
      const known = current.connections.some((c) => c.name === next.name);
      return {
        ...current,
        connections: known
          ? current.connections.map((c) => (c.name === next.name ? next : c))
          : [...current.connections, next],
      };
    });
  }

  async function change(action: () => Promise<SavedConnection>) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      put(await action());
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
    if (!enabled) {
      change(() => setConnectionMcp(adminKey, name, false));
      return;
    }
    if (!list?.admin_enabled) {
      setError(
        "Habilitar MCP pide la clave de administrador. Poné ADMIN_ENABLED=true y una ADMIN_KEY en el archivo .env, y reiniciá el backend.",
      );
      return;
    }
    const enable = (key: string) => {
      if (window.confirm(question))
        change(() => setConnectionMcp(key, name, true));
    };
    if (adminKey) enable(adminKey);
    else
      setLocked({
        reason: `Para habilitar ${label} para MCP hace falta la clave.`,
        run: enable,
      });
  }

  function toggleActive(
    { name, label, mcp }: SavedConnection,
    active: boolean,
  ) {
    const question =
      `¿Desactivar ${label}?\n\nDeja de estar disponible` +
      (mcp ? " y se apaga su acceso por MCP" : "") +
      ". Sus reglas se conservan y la podés reactivar.";
    if (!active && !window.confirm(question)) return;
    change(() => setConnectionActive(adminKey, name, active));
  }

  async function switchTo({ name }: SavedConnection) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await switchDatabase(name);
      // Carga completa: Recientes, reglas y diagrama de esa base
      window.location.assign(new URL("/", window.location.href));
    } catch (failure) {
      setError(failed(failure));
      setBusy(false);
    }
  }

  function edit(target: SavedConnection | "new") {
    setLocked(null);
    setError(null);
    setNotice(null);
    setEditing(target);
  }

  function handleSaved(saved: SavedConnection) {
    const lostMcp =
      editing !== null && editing !== "new" && editing.mcp && !saved.mcp;
    const usable = saved.active && !saved.admin_only;
    put(saved);
    setEditing(null);
    if (editing === "new" && usable && !saved.warning) {
      switchTo(saved); // una base nueva se usa enseguida
      return;
    }
    setNotice(
      `${saved.label} quedó guardada` +
        (saved.warning
          ? `, pero no se pudo leer su esquema. ${saved.warning}`
          : !saved.active
            ? " y sigue desactivada."
            : saved.admin_only
              ? ". Elegila en Administrar: no se usa para consultas."
              : ". Para preguntarle o explorarla, tocá «Usar».") +
        (lostMcp ? " Se apagó su acceso por MCP: ahora es otra conexión." : ""),
    );
    router.refresh();
  }

  if (editing) {
    return (
      <ConnectionForm
        adminKey={adminKey}
        adminEnabled={list?.admin_enabled ?? false}
        demo={list?.demo ?? false}
        connection={editing === "new" ? null : editing}
        onSaved={handleSaved}
        onCancel={() => setEditing(null)}
      />
    );
  }

  return (
    <>
      <p className="prose-answer mb-5 text-muted">
        Las bases con un usuario de solo lectura se usan para preguntar. Si el
        usuario puede escribir, solo se usan en Administrar.
      </p>
      {list?.demo && (
        <p className="mb-5">
          Esta es la versión de demostración: conectar bases está disponible en
          la versión local.
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={requestNew}
          // Sin disabled: tocarlo explica por qué no está disponible
          aria-disabled={list?.demo || undefined}
          className="button-primary"
        >
          {list?.demo ? (
            <Lock aria-hidden size={16} strokeWidth={1.75} />
          ) : (
            <Plus aria-hidden size={16} strokeWidth={1.75} />
          )}
          Conectar base
        </button>
        {list?.admin_enabled && !adminKey && !locked && (
          <button
            type="button"
            onClick={() =>
              setLocked({
                reason:
                  "Para ver las bases que pueden escribir hace falta la clave.",
              })
            }
            className="button-quiet"
          >
            <KeyRound aria-hidden size={16} strokeWidth={1.75} />
            Ver las de administrador
          </button>
        )}
      </div>
      {locked && (
        <KeyForm
          key={locked.reason}
          className="mt-4"
          reason={locked.reason}
          onUnlock={(key) => {
            setLocked(null);
            locked.run?.(key);
          }}
          onCancel={() => setLocked(null)}
        />
      )}
      {demoNotice && (
        <ConnectInDemo onClose={() => setDemoNotice(false)} />
      )}
      <div aria-live="polite" className="mt-4 empty:hidden">
        {error && <p className="text-danger">{error}</p>}
        {notice && <p className="text-good">{notice}</p>}
      </div>
      {list ? (
        <ul className="mt-5 grid grid-cols-[repeat(auto-fill,minmax(min(24rem,100%),1fr))] gap-4">
          {list.connections.map((connection) => (
            <ConnectionCard
              key={connection.name}
              adminKey={adminKey}
              demo={list.demo}
              connection={connection}
              busy={busy}
              onEdit={() => edit(connection)}
              onActive={(active) => toggleActive(connection, active)}
              onMcp={(enabled) => toggleMcp(connection, enabled)}
              onUse={() => switchTo(connection)}
            />
          ))}
        </ul>
      ) : (
        !error && <p className="mt-5 text-muted">Cargando…</p>
      )}
    </>
  );
}
