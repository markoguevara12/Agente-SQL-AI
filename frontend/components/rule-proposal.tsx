"use client";

import Link from "next/link";
import { useState } from "react";
import { describeRule } from "@/lib/rules";
import type { RuleDraft, RuleProposal } from "@/lib/types";
import { RuleForm } from "./rule-form";

/** Regla dictada en el chat: se puede corregir, y no se guarda hasta confirmarla. */
export function RuleProposalView({ proposal }: { proposal: RuleProposal }) {
  const [saved, setSaved] = useState<RuleDraft | null>(null);
  const [cancelled, setCancelled] = useState(false);

  return (
    <div aria-live="polite">
      {cancelled && <p className="text-sm text-muted">No se guardó la regla.</p>}
      {saved && (
        <p>
          Regla guardada{saved.group && ` para ${saved.group}`}
          {saved.code && ` para ${saved.code}`}:{" "}
          {describeRule({ type: saved.type, value: saved.value ?? 0 }).toLowerCase()}. Se usa desde
          la próxima pregunta.{" "}
          <Link href="/reglas" className="underline underline-offset-4">
            Ver reglas
          </Link>
        </p>
      )}
      {!saved && !cancelled && (
        <section aria-label="Regla para confirmar" className="rounded border border-axis p-4">
          <p className="mb-4">Entendí esta regla. Revisala: se guarda recién cuando la confirmes.</p>
          <RuleForm
            initial={proposal.rule}
            book={proposal.book}
            onSaved={setSaved}
            onCancel={() => setCancelled(true)}
          />
        </section>
      )}
    </div>
  );
}
