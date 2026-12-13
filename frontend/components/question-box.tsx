"use client";

import { ArrowUp } from "lucide-react";
import type { FormEvent, KeyboardEvent } from "react";

export function QuestionBox({
  value,
  busy,
  onChange,
  onAsk,
}: {
  value: string;
  busy: boolean;
  onChange: (value: string) => void;
  onAsk: (question: string) => void;
}) {
  const text = value.trim();
  const canAsk = !busy && text.length >= 3;

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (canAsk) onAsk(text);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // isComposing: ese Enter confirma un carácter del teclado, no la pregunta
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    if (canAsk) onAsk(text);
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="flex items-end gap-2 rounded-3xl border border-axis bg-raised p-2 pl-5 shadow-soft transition-colors duration-150 focus-within:border-accent"
    >
      <textarea
        aria-label="Tu pregunta"
        rows={1}
        maxLength={500}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={handleKeyDown}
        placeholder="¿Cuánto se vendió en Heredia este año?"
        className="field-sizing-content max-h-48 min-h-10 min-w-0 flex-1 resize-none bg-transparent py-2 outline-none"
      />
      <button
        type="submit"
        aria-label="Preguntar"
        disabled={!canAsk}
        className="button-primary size-10 shrink-0 rounded-full p-0"
      >
        <ArrowUp aria-hidden size={20} strokeWidth={1.75} />
      </button>
    </form>
  );
}
