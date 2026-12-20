"use client";

import { useEffect, useEffectEvent, useState, type FormEvent } from "react";
import { setAdminKey, useAdminKey } from "@/lib/admin-key";
import { describeExecution, describeImpact } from "@/lib/admin";
import {
  approveProposal,
  createProposal,
  messageOf,
  readAdminDatabases,
  QueryError,
  rejectProposal,
} from "@/lib/client";
import { proposalHandoff } from "@/lib/handoff";
import type { Database, Execution, Proposal } from "@/lib/types";
import { KeyForm } from "./key-form";
import { ResultTable } from "./result-table";
import { SqlCode } from "./sql-code";
import { SqlEditor } from "./sql-editor";

type Outcome = { proposal: Proposal } & (
  | { status: "done"; execution: Execution }
  | { status: "rejected" }
  | { status: "failed"; message: string }
);

function ProposalReview({
  proposal,
  busy,
  approver,
  onApproverChange,
  onApprove,
  onReject,
  onEdit,
}: {
  proposal: Proposal;
  busy: boolean;
  approver: string;
  onApproverChange: (name: string) => void;
  onApprove: (confirmation: string) => void;
  onReject: () => void;
  onEdit: (sql: string) => void;
}) {
  const [confirmation, setConfirmation] = useState("");
  const confirmed = !proposal.confirmation || confirmation.trim() === proposal.confirmation;

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (confirmed && !busy) onApprove(confirmation);
  }

  return (
    <section aria-label="Propuesta para aprobar" className="card appear mt-6 p-5">
      <h2 className="text-xl font-medium text-balance">{proposal.request}</h2>
      <p className="prose-answer mt-2">
        {proposal.explanation ?? "La IA no pudo explicarla. Revisá el SQL antes de aprobar."}
      </p>
      <SqlCode sql={proposal.sql} />
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
        <dt className="text-muted">Tablas</dt>
        <dd className="font-mono">{proposal.tables.join(", ") || "ninguna"}</dd>
        <dt className="text-muted">Impacto</dt>
        <dd>{describeImpact(proposal)}</dd>
        {proposal.cascades_to.length > 0 && (
          <>
            <dt className="text-muted">También cambian</dt>
            <dd className="text-danger">
              <span className="font-mono">{proposal.cascades_to.join(", ")}</span>, por sus llaves
              foráneas
            </dd>
          </>
        )}
      </dl>
      <SqlEditor
        sql={proposal.sql}
        busy={busy}
        defaultOpen={false}
        onRun={onEdit}
        title="Editar el SQL"
        action="Revisar de nuevo"
      />

      <form onSubmit={handleSubmit} className="mt-4 space-y-3 border-t border-line pt-4">
        {proposal.can_run === false && (
          <p className="text-sm text-muted">
            En la demo no se ejecuta: no se puede revertir dentro de una transacción.
          </p>
        )}
        {proposal.confirmation && (
          <div>
            <p className="mb-2 text-danger">{proposal.risk}</p>
            <label htmlFor="confirmation" className="mb-1 block text-sm">
              Para aprobar, escribí{" "}
              <strong className="font-mono font-semibold">{proposal.confirmation}</strong>
            </label>
            <input
              id="confirmation"
              autoComplete="off"
              spellCheck={false}
              value={confirmation}
              onChange={(event) => setConfirmation(event.target.value)}
              className="field font-mono"
            />
          </div>
        )}
        <div>
          <label htmlFor="approver" className="mb-1 block text-sm">
            Tu nombre, para la auditoría
          </label>
          <input
            id="approver"
            required
            minLength={2}
            maxLength={80}
            value={approver}
            onChange={(event) => onApproverChange(event.target.value)}
            className="field"
          />
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="submit"
            disabled={busy || !confirmed || proposal.can_run === false}
            className="button-primary"
          >
            {busy ? "Trabajando…" : "Aprobar y ejecutar"}
          </button>
          <button type="button" disabled={busy} onClick={onReject} className="button-quiet">
            Rechazar
          </button>
        </div>
      </form>
    </section>
  );
}

function OutcomeView({ outcome }: { outcome: Outcome }) {
  return (
    <li className="border-t border-line py-4">
      <p className="font-medium">{outcome.proposal.request}</p>
      {outcome.status === "done" && (
        <p className="text-sm text-muted">{describeExecution(outcome.execution)}</p>
      )}
      {outcome.status === "rejected" && (
        <p className="text-sm text-muted">Rechazada. No se ejecutó.</p>
      )}
      {outcome.status === "failed" && <p className="text-sm text-danger">{outcome.message}</p>}
      <SqlCode sql={outcome.proposal.sql} />
      {outcome.status === "done" && outcome.execution.result && (
        <div className="mt-2">
          <ResultTable result={outcome.execution.result} />
        </div>
      )}
    </li>
  );
}

/** `current` es la base elegida en el menú. Acá se puede elegir otra, aun las que no consultan. */
/** `demo`: se entra sin clave, y lo que se aprueba se ejecuta y se revierte. */
export function AdminPanel({ current, demo = false }: { current: string | null; demo?: boolean }) {
  const storedKey = useAdminKey();
  // En la demo el backend no pide clave: cualquier valor sirve para seguir adelante
  const key = demo ? "demo" : storedKey;
  const [databases, setDatabases] = useState<Database[] | null>(null);
  const [chosen, setChosen] = useState<string | null>(null);
  const [request, setRequest] = useState("");
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [approver, setApprover] = useState("");
  const [outcomes, setOutcomes] = useState<Outcome[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const available = (name: string | null) => databases?.some((item) => item.name === name);
  const base = available(chosen)
    ? chosen
    : available(current)
      ? current
      : (databases?.[0]?.name ?? null);

  useEffect(() => {
    if (!key) return;
    readAdminDatabases(key).then(setDatabases, (failure) => {
      if (failure instanceof QueryError && failure.status === 401) setAdminKey(null);
      else setError(messageOf(failure));
    });
  }, [key]);

  /** Devuelve el mensaje del error, o null si hay que volver a pedir la clave. */
  function failed(failure: unknown) {
    if (failure instanceof QueryError && failure.status === 401) {
      setAdminKey(null);
      return null;
    }
    return messageOf(failure);
  }

  async function propose(currentKey: string, target: string, text: string, sql: string | null) {
    setBusy(true);
    setError(null);
    try {
      const next = await createProposal(currentKey, target, text, sql);
      // La anterior ya no se va a usar: queda registrada como rechazada
      if (proposal && base) rejectProposal(currentKey, base, proposal.id).catch(() => {});
      setProposal(next);
      setRequest("");
    } catch (failure) {
      setError(failed(failure));
    } finally {
      setBusy(false);
    }
  }

  async function close(action: (key: string, proposal: Proposal) => Promise<Outcome>) {
    if (!key || !proposal) return;
    setBusy(true);
    setError(null);
    let outcome: Outcome;
    try {
      outcome = await action(key, proposal);
    } catch (failure) {
      const message = failed(failure);
      if (message === null) {
        setBusy(false);
        return;
      }
      outcome = { proposal, status: "failed", message };
    }
    setOutcomes((all) => [outcome, ...all]);
    setProposal(null);
    setBusy(false);
  }

  // Índice sugerido en el chat. Si todavía no se entró, espera a la clave.
  const onHandoff = useEffectEvent((pending: { request: string; sql: string }) => {
    if (!key || !current) return;
    setChosen(current); // el chat trabaja con la base del menú
    propose(key, current, pending.request, pending.sql);
  });
  const ready = key !== null && databases !== null;
  useEffect(() => {
    if (ready) return proposalHandoff.receive((pending) => onHandoff(pending));
  }, [ready]);

  if (!key) return <KeyForm />;
  if (!databases || !base) {
    return (
      <p role={error ? "alert" : undefined} className={error ? "text-danger" : "text-muted"}>
        {error ??
          (databases
            ? "No hay ninguna base para administrar. Agregá en Conexiones una de PostgreSQL con un usuario que pueda escribir."
            : "Cargando…")}
      </p>
    );
  }

  function choose(next: string) {
    // La propuesta pendiente era para la otra base: queda registrada como rechazada
    if (key && base && proposal) rejectProposal(key, base, proposal.id).catch(() => {});
    setProposal(null);
    setError(null);
    setChosen(next);
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const text = request.trim();
    if (key && base && !busy && text.length >= 3) propose(key, base, text, null);
  }

  return (
    <div className="mt-6 grid gap-x-12 gap-y-10 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <div>
        {databases.length > 1 && (
          <div className="mb-4">
            <label htmlFor="admin-base" className="mb-1 block font-medium">
              Base
            </label>
            <select
              id="admin-base"
              disabled={busy}
              value={base}
              onChange={(event) => choose(event.target.value)}
              className="field"
            >
              {databases.map(({ name, label }) => (
                <option key={name} value={name}>
                  {label}
                </option>
              ))}
            </select>
          </div>
        )}
        <form onSubmit={handleSubmit}>
          <label htmlFor="request" className="mb-1 block font-medium">
            ¿Qué querés cambiar?
          </label>
          <textarea
            id="request"
            rows={2}
            required
            minLength={3}
            maxLength={500}
            value={request}
            onChange={(event) => setRequest(event.target.value)}
            placeholder="Subí 5% el precio de los productos de limpieza"
            className="field"
          />
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <button type="submit" disabled={busy} className="button-primary">
              Preparar propuesta
            </button>
            <p className="text-sm text-muted">Nada se ejecuta hasta que lo aprobés.</p>
          </div>
        </form>

        <div aria-live="polite">
          {busy && !proposal && <p className="mt-4 text-muted">Preparando la propuesta…</p>}
          {error && <p className="mt-4 text-danger">{error}</p>}
        </div>

        {proposal && (
          <ProposalReview
            key={proposal.id}
            proposal={proposal}
            busy={busy}
            approver={approver}
            onApproverChange={setApprover}
            onApprove={(confirmation) =>
              close(async (currentKey, current) => ({
                proposal: current,
                status: "done",
                execution: await approveProposal(currentKey, base, current.id, {
                  approved_by: approver,
                  confirmation,
                }),
              }))
            }
            onReject={() =>
              close(async (currentKey, current) => {
                await rejectProposal(currentKey, base, current.id);
                return { proposal: current, status: "rejected" };
              })
            }
            onEdit={(sql) => propose(key, base, proposal.request, sql)}
          />
        )}

      </div>

      <section aria-live="polite">
        <h2 className="mb-2 text-xl font-medium">En esta sesión</h2>
        {outcomes.length === 0 ? (
          <p className="text-sm text-muted">
            Acá quedan las propuestas que aprobés o rechaces, hasta que recargues la página.
          </p>
        ) : (
          <ul>
            {outcomes.map((outcome) => (
              <OutcomeView key={outcome.proposal.id} outcome={outcome} />
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
