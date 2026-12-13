"use client";

import { ChevronRight, Play, Undo2 } from "lucide-react";
import { useState } from "react";
import { SqlTokens } from "./sql-code";

export function SqlEditor({
  sql,
  busy,
  defaultOpen,
  onRun,
  title = "Ver y editar el SQL",
  action = "Ejecutar SQL",
}: {
  sql: string;
  busy: boolean;
  defaultOpen: boolean;
  onRun: (sql: string) => void;
  title?: string;
  action?: string;
}) {
  const [draft, setDraft] = useState(sql);
  const [open, setOpen] = useState(defaultOpen);
  const canRun = !busy && draft.trim() !== "";

  return (
    <details
      className="group mt-4"
      open={open}
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary className="inline-flex list-none items-center gap-1 text-sm text-muted transition-colors duration-150 hover:text-foreground">
        <ChevronRight
          aria-hidden
          size={16}
          strokeWidth={1.75}
          className="transition-transform duration-150 group-open:rotate-90"
        />
        {title}
      </summary>
      <div className="mt-2 max-h-[28rem] overflow-y-auto rounded-2xl border border-line bg-code focus-within:border-accent-line">
        {/* El texto con colores va debajo y da el alto; el campo, transparente, encima */}
        <div className="grid">
          <pre aria-hidden className="sql-text col-start-1 row-start-1">
            <SqlTokens sql={draft} />{" "}
          </pre>
          <textarea
            aria-label="SQL de la consulta"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && (event.ctrlKey || event.metaKey) && canRun) onRun(draft);
            }}
            maxLength={10_000}
            spellCheck={false}
            className="sql-text col-start-1 row-start-1 resize-none overflow-hidden bg-transparent text-transparent caret-foreground outline-none selection:bg-accent/25 selection:text-transparent"
          />
        </div>
      </div>
      <div className="mt-2 flex gap-2">
        <button
          type="button"
          disabled={!canRun}
          onClick={() => onRun(draft)}
          className="button-primary"
        >
          <Play aria-hidden size={16} strokeWidth={1.75} />
          {action}
        </button>
        {draft !== sql && (
          <button type="button" onClick={() => setDraft(sql)} className="button-quiet">
            <Undo2 aria-hidden size={16} strokeWidth={1.75} />
            Deshacer cambios
          </button>
        )}
      </div>
    </details>
  );
}
