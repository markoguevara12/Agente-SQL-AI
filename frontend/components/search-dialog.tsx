"use client";

import { Search } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { searchHistory, useHistory, type HistoryEntry } from "@/lib/history";
import { useConnection } from "./shell";

export function SearchDialog({
  onPick,
  onClose,
}: {
  onPick: (entry: HistoryEntry) => void;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [query, setQuery] = useState("");
  const history = useHistory(useConnection().current?.name ?? "");
  const matches = searchHistory(history, query);

  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  return (
    <dialog
      ref={dialog}
      aria-label="Buscar en el historial"
      onClose={onClose}
      // El fondo es parte del diálogo: un clic directo sobre él es un clic afuera
      onClick={(event) => event.target === event.currentTarget && onClose()}
      className="card mx-auto mt-[15dvh] w-[min(36rem,calc(100vw-2rem))] overflow-hidden text-foreground backdrop:bg-black/40"
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (matches[0]) onPick(matches[0]);
        }}
        className="flex items-center gap-3 border-b border-line px-4"
      >
        <Search aria-hidden size={18} strokeWidth={1.75} className="text-muted" />
        <input
          autoFocus
          type="search"
          aria-label="Buscar en el historial"
          placeholder="Buscar en tus preguntas"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          className="min-w-0 flex-1 bg-transparent py-4 outline-none"
        />
      </form>
      <div className="max-h-[50dvh] overflow-y-auto p-2" aria-live="polite">
        {matches.length === 0 ? (
          <p className="px-3 py-4 text-sm text-muted">
            {history.length === 0 ? "Todavía no hiciste preguntas." : "Ninguna pregunta coincide."}
          </p>
        ) : (
          <ul>
            {matches.map((entry) => (
              <li key={`${entry.date}${entry.question}`}>
                <button
                  type="button"
                  onClick={() => onPick(entry)}
                  className="w-full rounded-xl px-3 py-2.5 text-left text-sm transition-colors duration-150 hover:bg-hover"
                >
                  {entry.question}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </dialog>
  );
}
