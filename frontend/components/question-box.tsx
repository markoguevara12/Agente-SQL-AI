"use client";

import { ArrowUp } from "lucide-react";
import { useEffect, useState, type FormEvent, type KeyboardEvent } from "react";

const ROTATE_MS = 5000;

/** Una pregunta de ejemplo distinta cada tanto, mientras la caja está vacía. */
function usePlaceholder(examples: string[], paused: boolean) {
  const [turn, setTurn] = useState(0);
  const still = paused || examples.length < 2;
  useEffect(() => {
    if (still || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timer = setInterval(() => setTurn((current) => current + 1), ROTATE_MS);
    return () => clearInterval(timer);
  }, [still]);
  return examples[turn % examples.length] ?? "Preguntale algo a tu base…";
}

export function QuestionBox({
  value,
  busy,
  large,
  examples,
  onChange,
  onAsk,
}: {
  value: string;
  busy: boolean;
  /** Dos líneas de alto, para la pantalla de inicio. */
  large: boolean;
  examples: string[];
  onChange: (value: string) => void;
  onAsk: (question: string) => void;
}) {
  const placeholder = usePlaceholder(examples, value !== "");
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
      className="flex items-end gap-2 rounded-3xl border border-axis bg-raised p-2.5 pl-5 shadow-soft transition-colors duration-150 focus-within:border-accent-line"
    >
      <textarea
        aria-label="Tu pregunta"
        rows={large ? 3 : 1}
        maxLength={500}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={handleKeyDown}
        placeholder={placeholder}
        className={`field-sizing-content max-h-48 min-w-0 flex-1 resize-none bg-transparent py-2 outline-none ${large ? "min-h-22" : "min-h-10"}`}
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
