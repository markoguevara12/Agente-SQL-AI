"use client";

import { Pencil, Plus, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition, type FormEvent } from "react";
import { deleteGroup, deleteRule, QueryError, updateGroup } from "@/lib/client";
import { describeRule, describeTarget, parsePatterns, RULE_TYPES } from "@/lib/rules";
import type { Group, RuleBook, RuleDraft, RuleType } from "@/lib/types";
import { EMPTY_RULE, PatternsField, RuleForm } from "./rule-form";

function GroupForm({
  group,
  busy,
  onSave,
  onCancel,
}: {
  group: Group;
  busy: boolean;
  onSave: (name: string, patterns: string[]) => void;
  onCancel: () => void;
}) {
  const [name, setName] = useState(group.name);
  const [patterns, setPatterns] = useState(group.patterns.join(", "));

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (!busy) onSave(name, parsePatterns(patterns));
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <div>
        <label htmlFor={`name-${group.id}`} className="mb-1 block text-sm">
          Nombre del grupo
        </label>
        <input
          id={`name-${group.id}`}
          required
          maxLength={40}
          value={name}
          onChange={(event) => setName(event.target.value)}
          className="field"
        />
      </div>
      <PatternsField id={`patterns-${group.id}`} value={patterns} onChange={setPatterns} />
      <div className="flex gap-2">
        <button type="submit" disabled={busy} className="button-primary">
          Guardar grupo
        </button>
        <button type="button" disabled={busy} onClick={onCancel} className="button-quiet">
          Cancelar
        </button>
      </div>
    </form>
  );
}

export function RulesPanel({ book }: { book: RuleBook }) {
  const router = useRouter();
  const [refreshing, startRefresh] = useTransition();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState<RuleDraft | null>(null);
  const [editingGroup, setEditingGroup] = useState<number | null>(null);
  const busy = saving || refreshing;

  const refresh = () => startRefresh(() => router.refresh());
  // Al volver a la página, Next.js muestra la copia anterior: pudo cambiar desde el chat
  useEffect(() => startRefresh(() => router.refresh()), [router]);

  async function change(action: () => Promise<RuleBook>) {
    setSaving(true);
    setError(null);
    try {
      await action();
      setEditingGroup(null);
    } catch (failure) {
      setError(failure instanceof QueryError ? failure.message : "Ocurrió un error inesperado.");
    } finally {
      setSaving(false);
      refresh();
    }
  }

  function removeGroup(group: Group) {
    const own = book.rules.filter((rule) => rule.group_id === group.id).length;
    const also = own === 0 ? "" : own === 1 ? " También se borra su regla." : ` También se borran sus ${own} reglas.`;
    if (window.confirm(`¿Borrar el grupo ${group.name}?${also}`)) {
      change(() => deleteGroup(group.id));
    }
  }

  return (
    <>
      <div aria-live="polite">{error && <p className="mb-4 text-danger">{error}</p>}</div>

      <section aria-labelledby="rules-title">
        <h2 id="rules-title" className="mb-2 text-xl font-medium">
          Reglas
        </h2>
        {book.rules.length === 0 ? (
          <p className="text-muted">
            Todavía no hay. Creá una acá, o dictala en el chat: «para bebidas, avisame cuando queden
            menos de 20».
          </p>
        ) : (
          (Object.keys(RULE_TYPES) as RuleType[]).map((type) => {
            const rules = book.rules.filter((rule) => rule.type === type);
            if (rules.length === 0) return null;
            return (
              <div key={type} className="mb-4">
                <h3 className="text-sm text-muted">{RULE_TYPES[type].label}</h3>
                <ul>
                  {rules.map((rule) => {
                    const group = book.groups.find((item) => item.id === rule.group_id);
                    return (
                      <li
                        key={rule.id}
                        className="flex flex-wrap items-center gap-x-4 gap-y-2 border-b border-line py-3"
                      >
                        <p className="min-w-0 flex-1 basis-60">
                          <span className="font-medium">{describeTarget(rule, book.groups)}</span>
                          <br />
                          <span className="text-sm">{describeRule(rule)}</span>
                        </p>
                        <div className="flex gap-2">
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() =>
                              setDraft({
                                type: rule.type,
                                value: rule.value,
                                group: group?.name ?? null,
                                code: rule.code,
                                patterns: [],
                              })
                            }
                            className="button-quiet"
                          >
                            <Pencil aria-hidden size={16} strokeWidth={1.75} />
                            Editar
                          </button>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => change(() => deleteRule(rule.id))}
                            className="button-quiet"
                          >
                            <Trash2 aria-hidden size={16} strokeWidth={1.75} />
                            Borrar
                          </button>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </div>
            );
          })
        )}

        {draft ? (
          <div className="card appear mt-4 p-5">
            <RuleForm
              // La clave reinicia el formulario al elegir otra regla para editar
              key={JSON.stringify(draft)}
              initial={draft}
              book={book}
              valueOnly={draft.value !== null}
              onSaved={() => {
                setDraft(null);
                refresh();
              }}
              onCancel={() => setDraft(null)}
            />
          </div>
        ) : (
          <button
            type="button"
            onClick={() => setDraft({ ...EMPTY_RULE, group: "" })}
            className="button-primary mt-4"
          >
            <Plus aria-hidden size={16} strokeWidth={1.75} />
            Agregar regla
          </button>
        )}
      </section>

      {book.groups.length > 0 && (
        <section aria-labelledby="groups-title" className="mt-10">
          <h2 id="groups-title" className="mb-2 text-xl font-medium">
            Grupos de productos
          </h2>
          <p className="text-sm text-muted">
            También los podés nombrar en cualquier pregunta: «¿cuánto vendió {book.groups[0].name}{" "}
            este mes?».
          </p>
          <ul className="mt-2">
            {book.groups.map((group) => (
              <li key={group.id} className="border-b border-line py-3">
                {editingGroup === group.id ? (
                  <GroupForm
                    group={group}
                    busy={busy}
                    onSave={(name, patterns) => change(() => updateGroup(group.id, name, patterns))}
                    onCancel={() => setEditingGroup(null)}
                  />
                ) : (
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                    <p className="min-w-0 flex-1 basis-60">
                      <span className="font-medium">{group.name}</span>
                      <br />
                      <span className="font-mono text-sm break-words">
                        {group.patterns.join(", ")}
                      </span>
                    </p>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => setEditingGroup(group.id)}
                        className="button-quiet"
                      >
                        <Pencil aria-hidden size={16} strokeWidth={1.75} />
                        Editar
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => removeGroup(group)}
                        className="button-quiet"
                      >
                        <Trash2 aria-hidden size={16} strokeWidth={1.75} />
                        Borrar
                      </button>
                    </div>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
