"use client";

import { Lock, Pencil, Plus, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition, type FormEvent } from "react";
import { setMenuOpen } from "@/lib/shell";
import { deleteGroup, deleteRule, QueryError, updateGroup } from "@/lib/client";
import {
  describeProducts,
  describeRule,
  describeTarget,
  parsePatterns,
  RULE_TYPES,
} from "@/lib/rules";
import type { Group, RuleBook, RuleDraft, RuleType } from "@/lib/types";
import AvatarPixel from "./avatar-pixel";
import { RulesInDemo } from "./demo-notice";
import { EMPTY_RULE, PatternsField, RuleForm } from "./rule-form";
import { useConnection } from "./shell";
import { SidebarSlot } from "./sidebar-slot";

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

/** Todas, las de un tipo o las de un grupo. */
type Filter = { type: RuleType } | { group: number } | null;

function FilterButton({
  label,
  count,
  active,
  onSelect,
}: {
  label: string;
  count: number;
  active: boolean;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      aria-pressed={active}
      onClick={() => {
        onSelect();
        setMenuOpen(false);
      }}
      className="flex w-full items-center justify-between gap-2 rounded-xl px-3 py-2 text-left text-sm transition-colors duration-150 hover:bg-hover aria-pressed:bg-hover aria-pressed:font-medium"
    >
      <span className="truncate">{label}</span>
      <span className="text-xs text-muted">{count}</span>
    </button>
  );
}

/** Reglas y grupos comparten la grilla: tarjetas del mismo ancho, que se acomodan solas. */
const CARD_GRID = "grid grid-cols-[repeat(auto-fill,minmax(min(280px,100%),1fr))] gap-3";
const CARD = "card flex flex-col justify-between gap-3 p-4";

const ACTIONS = {
  add: { label: "Agregar regla", Icon: Plus, style: "button-primary" },
  edit: { label: "Editar", Icon: Pencil, style: "button-quiet" },
  delete: { label: "Borrar", Icon: Trash2, style: "button-quiet" },
} as const;

/** En la demo se ve apagado, con candado, pero tocarlo explica por qué: no cambia nada. */
function Action({
  kind,
  demo,
  onDemo,
  onClick,
  disabled = false,
  className = "",
}: {
  kind: keyof typeof ACTIONS;
  demo: boolean;
  onDemo: () => void;
  onClick: () => void;
  disabled?: boolean;
  className?: string;
}) {
  const { label, Icon, style } = ACTIONS[kind];
  return (
    <button
      type="button"
      disabled={!demo && disabled}
      aria-disabled={demo || undefined}
      title={demo ? `${label}: no disponible en la versión demo` : undefined}
      onClick={demo ? onDemo : onClick}
      className={`${style} ${className}`}
    >
      {demo ? (
        <Lock aria-hidden size={16} strokeWidth={1.75} />
      ) : (
        <Icon aria-hidden size={16} strokeWidth={1.75} />
      )}
      {label}
    </button>
  );
}

export function RulesPanel({ book }: { book: RuleBook }) {
  const router = useRouter();
  const [refreshing, startRefresh] = useTransition();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState<RuleDraft | null>(null);
  const [editingGroup, setEditingGroup] = useState<number | null>(null);
  const [chosen, setFilter] = useState<Filter>(null);
  const busy = saving || refreshing;
  const { demo } = useConnection();
  const [notice, setNotice] = useState(false);
  const showNotice = () => setNotice(true);

  // Si se borró el grupo elegido, se vuelve a mostrar todo
  const filter =
    chosen && "group" in chosen && !book.groups.some((group) => group.id === chosen.group)
      ? null
      : chosen;
  const rules = book.rules.filter(
    (rule) =>
      !filter || ("type" in filter ? rule.type === filter.type : rule.group_id === filter.group),
  );
  const groups = book.groups.filter(
    (group) => !filter || !("group" in filter) || group.id === filter.group,
  );

  const empty = book.rules.length === 0 && book.groups.length === 0 && !draft;
  const addRule = () => setDraft({ ...EMPTY_RULE, group: "" });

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
      <SidebarSlot path="/reglas">
        <FilterButton
          label="Todas las reglas"
          count={book.rules.length}
          active={!filter}
          onSelect={() => setFilter(null)}
        />
        {(Object.keys(RULE_TYPES) as RuleType[]).map((type) => (
          <FilterButton
            key={type}
            label={RULE_TYPES[type].label}
            count={book.rules.filter((rule) => rule.type === type).length}
            active={filter !== null && "type" in filter && filter.type === type}
            onSelect={() => setFilter({ type })}
          />
        ))}
        {book.groups.length > 0 && (
          <p className="mb-1 mt-4 px-3 text-xs font-medium text-muted">Grupos</p>
        )}
        {book.groups.map((group) => (
          <FilterButton
            key={group.id}
            label={group.name}
            count={book.rules.filter((rule) => rule.group_id === group.id).length}
            active={filter !== null && "group" in filter && filter.group === group.id}
            onSelect={() => setFilter({ group: group.id })}
          />
        ))}
      </SidebarSlot>

      <div aria-live="polite">{error && <p className="mb-4 text-danger">{error}</p>}</div>

      {empty ? (
        <div className="mx-auto mt-[10dvh] flex max-w-md flex-col items-center text-center">
          <AvatarPixel size={72} />
          <p className="mt-4 text-xl font-medium">Enseñame cómo trabajás</p>
          <p className="mt-2 text-muted">
            Contame tus criterios, como cuándo un producto está por agotarse, y los uso en cada
            respuesta.
          </p>
          <Action kind="add" demo={demo} onDemo={showNotice} onClick={addRule} className="mt-5" />
        </div>
      ) : (
        <div className="space-y-10">
          <section aria-labelledby="rules-title">
            <h2 id="rules-title" className="mb-3 text-xl font-medium">
              Reglas
            </h2>
            {rules.length === 0 ? (
              <p className="text-muted">
                {filter
                  ? "No hay reglas de este tipo o grupo."
                  : "Todavía no hay. También las podés dictar en el chat."}
              </p>
            ) : (
              <ul className={CARD_GRID}>
                {(Object.keys(RULE_TYPES) as RuleType[])
                  .flatMap((type) => rules.filter((rule) => rule.type === type))
                  .map((rule) => {
                    const group = book.groups.find((item) => item.id === rule.group_id);
                    return (
                      <li key={rule.id} className={CARD}>
                        <div className="min-w-0">
                          <p className="card-label">{RULE_TYPES[rule.type].label}</p>
                          <p className="mt-1">
                            <span className="font-medium">{describeTarget(rule, book.groups)}</span>
                            <br />
                            <span className="text-sm">{describeRule(rule)}</span>
                          </p>
                        </div>
                        <div className="flex gap-2">
                          <Action
                            kind="edit"
                            demo={demo}
                            onDemo={showNotice}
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
                          />
                          <Action
                            kind="delete"
                            demo={demo}
                            onDemo={showNotice}
                            disabled={busy}
                            onClick={() => change(() => deleteRule(rule.id))}
                          />
                        </div>
                      </li>
                    );
                  })}
              </ul>
            )}

            {draft ? (
              <div className="card appear mt-4 max-w-2xl p-5">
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
              <Action kind="add" demo={demo} onDemo={showNotice} onClick={addRule} className="mt-4" />
            )}
          </section>

          <section aria-labelledby="groups-title">
            <h2 id="groups-title" className="mb-2 text-xl font-medium">
              Grupos de productos
            </h2>
            <p className="text-sm text-muted">
              {book.groups.length > 0
                ? `También los podés nombrar en cualquier pregunta: «¿cuánto vendió ${book.groups[0].name} este mes?».`
                : "Todavía no hay. Se crean al agregar una regla para un grupo, con los códigos de sus productos."}
            </p>
            <ul className={`mt-3 ${CARD_GRID}`}>
              {groups.map((group) => {
                const products = describeProducts(group.products);
                return editingGroup === group.id ? (
                  // El formulario necesita más lugar: ocupa la fila entera
                  <li key={group.id} className="card col-span-full max-w-2xl p-4">
                    <GroupForm
                      group={group}
                      busy={busy}
                      onSave={(name, patterns) => change(() => updateGroup(group.id, name, patterns))}
                      onCancel={() => setEditingGroup(null)}
                    />
                  </li>
                ) : (
                  <li key={group.id} className={CARD}>
                    <div className="min-w-0">
                      <p className="card-label">Grupo</p>
                      <p className="mt-1">
                        <span className="font-medium">{group.name}</span>
                        <br />
                        <span className="font-mono text-sm break-words">
                          {group.patterns.join(", ")}
                        </span>
                        {products && (
                          <>
                            <br />
                            <span className="text-sm text-muted">{products}</span>
                          </>
                        )}
                      </p>
                    </div>
                    <div className="flex gap-2">
                      <Action
                        kind="edit"
                        demo={demo}
                        onDemo={showNotice}
                        disabled={busy}
                        onClick={() => setEditingGroup(group.id)}
                      />
                      <Action
                        kind="delete"
                        demo={demo}
                        onDemo={showNotice}
                        disabled={busy}
                        onClick={() => removeGroup(group)}
                      />
                    </div>
                  </li>
                );
              })}
            </ul>
          </section>
        </div>
      )}

      {notice && <RulesInDemo onClose={() => setNotice(false)} />}
    </>
  );
}
