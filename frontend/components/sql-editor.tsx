"use client";

import { useState } from "react";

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
      className="mt-4"
      open={open}
      onToggle={(event) => setOpen(event.currentTarget.open)}
    >
      <summary className="cursor-pointer text-sm font-medium">{title}</summary>
      <textarea
        aria-label="SQL de la consulta"
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && (event.ctrlKey || event.metaKey) && canRun) onRun(draft);
        }}
        rows={Math.min(draft.split("\n").length + 1, 20)}
        maxLength={10_000}
        spellCheck={false}
        className="mt-2 w-full rounded border border-axis bg-surface p-3 font-mono text-sm"
      />
      <div className="mt-2 flex gap-2">
        <button
          type="button"
          disabled={!canRun}
          onClick={() => onRun(draft)}
          className="button-primary"
        >
          {action}
        </button>
        {draft !== sql && (
          <button type="button" onClick={() => setDraft(sql)} className="button-quiet">
            Deshacer cambios
          </button>
        )}
      </div>
    </details>
  );
}
