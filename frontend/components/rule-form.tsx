"use client";

import { useId, useState, type FormEvent } from "react";
import { QueryError, saveRule } from "@/lib/client";
import { describeRule, findGroup, findReplaced, parsePatterns, RULE_TYPES } from "@/lib/rules";
import type { RuleBook, RuleDraft, RuleType } from "@/lib/types";

export const FIELD =
  "w-full rounded border border-axis bg-surface px-3 py-2 disabled:opacity-60";

export const EMPTY_RULE: RuleDraft = {
  type: "stock_minimo",
  value: null,
  group: null,
  code: null,
  patterns: [],
};

type Target = "group" | "code" | "all";

const targetOf = (draft: RuleDraft): Target =>
  draft.group !== null ? "group" : draft.code !== null ? "code" : "all";

/** Sirve para crear una regla a mano y para revisar la que propuso la IA en el chat. */
export function RuleForm({
  initial,
  book,
  valueOnly = false,
  onSaved,
  onCancel,
}: {
  initial: RuleDraft;
  book: RuleBook;
  /** Al editar: con otro destino sería otra regla. */
  valueOnly?: boolean;
  onSaved: (rule: RuleDraft) => void;
  onCancel: () => void;
}) {
  const id = useId();
  const [type, setType] = useState<RuleType>(initial.type);
  const [target, setTarget] = useState<Target>(targetOf(initial));
  const [value, setValue] = useState(initial.value?.toString() ?? "");
  const [group, setGroup] = useState(initial.group ?? "");
  const [code, setCode] = useState(initial.code ?? "");
  const [patterns, setPatterns] = useState(initial.patterns.join(", "));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const byProduct = type === "stock_minimo";
  const toGroup = byProduct && target === "group";
  const existing = toGroup ? findGroup(book, group) : undefined;
  const draft: RuleDraft = {
    type,
    value: Number(value),
    group: toGroup ? group.trim() : null,
    code: byProduct && target === "code" ? code.trim().toUpperCase() : null,
    patterns: toGroup && !existing ? parsePatterns(patterns) : [],
  };
  const replaced = findReplaced(book, draft);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await saveRule(draft);
      onSaved(draft);
    } catch (failure) {
      setError(failure instanceof QueryError ? failure.message : "Ocurrió un error inesperado.");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div>
        <label htmlFor={`${id}-type`} className="mb-1 block text-sm">
          Qué define
        </label>
        <select
          id={`${id}-type`}
          disabled={valueOnly}
          value={type}
          onChange={(event) => setType(event.target.value as RuleType)}
          className={FIELD}
        >
          {Object.entries(RULE_TYPES).map(([name, { label }]) => (
            <option key={name} value={name}>
              {label}
            </option>
          ))}
        </select>
      </div>

      {byProduct && (
        <div>
          <label htmlFor={`${id}-target`} className="mb-1 block text-sm">
            A qué se aplica
          </label>
          <select
            id={`${id}-target`}
            disabled={valueOnly}
            value={target}
            onChange={(event) => setTarget(event.target.value as Target)}
            className={FIELD}
          >
            <option value="group">Un grupo de productos</option>
            <option value="code">Un producto</option>
            <option value="all">Todos los demás productos</option>
          </select>
        </div>
      )}

      {toGroup && (
        <div>
          <label htmlFor={`${id}-group`} className="mb-1 block text-sm">
            Nombre del grupo
          </label>
          <input
            id={`${id}-group`}
            disabled={valueOnly}
            required
            maxLength={40}
            list={`${id}-groups`}
            value={group}
            onChange={(event) => setGroup(event.target.value)}
            className={FIELD}
          />
          <datalist id={`${id}-groups`}>
            {book.groups.map((item) => (
              <option key={item.id} value={item.name} />
            ))}
          </datalist>
          {existing && (
            <p className="mt-1 text-sm text-muted">
              Códigos: <span className="font-mono">{existing.patterns.join(", ")}</span>
            </p>
          )}
        </div>
      )}
      {toGroup && !existing && (
        <PatternsField id={`${id}-patterns`} value={patterns} onChange={setPatterns} />
      )}

      {byProduct && target === "code" && (
        <div>
          <label htmlFor={`${id}-code`} className="mb-1 block text-sm">
            Código del producto
          </label>
          <input
            id={`${id}-code`}
            disabled={valueOnly}
            required
            maxLength={39}
            spellCheck={false}
            value={code}
            onChange={(event) => setCode(event.target.value)}
            className={`${FIELD} font-mono`}
          />
        </div>
      )}

      <div>
        <label htmlFor={`${id}-value`} className="mb-1 block text-sm">
          {RULE_TYPES[type].before}
        </label>
        <div className="flex items-center gap-2">
          <input
            id={`${id}-value`}
            type="number"
            required
            min={type === "venta_grande" ? 0.01 : 1}
            step={type === "venta_grande" ? 0.01 : 1}
            max={999_999_999_999}
            value={value}
            onChange={(event) => setValue(event.target.value)}
            className={`${FIELD} max-w-48`}
          />
          <span className="text-sm">{RULE_TYPES[type].unit}</span>
        </div>
      </div>

      {replaced && !valueOnly && (
        <p className="text-sm">
          Ya hay una regla para esto y se va a reemplazar: {describeRule(replaced).toLowerCase()}.
        </p>
      )}
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={busy} className="button-primary">
          {busy ? "Guardando…" : "Guardar regla"}
        </button>
        <button type="button" disabled={busy} onClick={onCancel} className="button-quiet">
          Cancelar
        </button>
      </div>
    </form>
  );
}

export function PatternsField({
  id,
  value,
  onChange,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-sm">
        Códigos del grupo
      </label>
      <textarea
        id={id}
        rows={2}
        required
        spellCheck={false}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        aria-describedby={`${id}-help`}
        className={`${FIELD} font-mono`}
      />
      <p id={`${id}-help`} className="mt-1 text-sm text-muted">
        Separados por comas. Con un asterisco al final entran todos los que empiezan así, también
        los productos nuevos: <span className="font-mono">BEB-*</span>
      </p>
    </div>
  );
}
