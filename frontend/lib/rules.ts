import type { Group, Rule, RuleBook, RuleDraft, RuleType } from "./types.ts";

export const RULE_TYPES: Record<RuleType, { label: string; before: string; unit: string }> = {
  stock_minimo: { label: "Producto por agotarse", before: "Quedan menos de", unit: "unidades" },
  cliente_inactivo: { label: "Cliente inactivo", before: "No compra hace más de", unit: "días" },
  venta_grande: { label: "Venta grande", before: "El total es de", unit: "o más" },
};

export function describeRule({ type, value }: { type: RuleType; value: number }) {
  const { before, unit } = RULE_TYPES[type];
  return `${before} ${value.toLocaleString("es-CR")} ${unit}`;
}

/** Códigos escritos con comas, espacios o saltos de línea. */
export function parsePatterns(text: string): string[] {
  return [...new Set(text.toUpperCase().split(/[\s,;]+/).filter(Boolean))];
}

export function findGroup(book: RuleBook, name: string): Group | undefined {
  const wanted = name.trim().replace(/\s+/g, " ").toLowerCase();
  return book.groups.find((group) => group.name.toLowerCase() === wanted);
}

/** La regla que ya existe para lo mismo: al guardar, se reemplaza su valor. */
export function findReplaced(book: RuleBook, draft: RuleDraft): Rule | undefined {
  const group = draft.group === null ? null : findGroup(book, draft.group);
  if (group === undefined) return undefined; // grupo nuevo
  return book.rules.find(
    (rule) =>
      rule.type === draft.type &&
      rule.group_id === (group?.id ?? null) &&
      rule.code === (draft.code?.trim().toUpperCase() ?? null),
  );
}

export function describeTarget(rule: Rule, groups: Group[]): string {
  if (rule.code) return `Producto ${rule.code}`;
  const group = groups.find((item) => item.id === rule.group_id);
  if (group) return `Grupo ${group.name}`;
  return rule.type === "stock_minimo" ? "Todos los demás productos" : "Toda la base";
}

/** «24 productos»; null si la base no los pudo contar. */
export function describeProducts(count: number | null | undefined): string | null {
  if (count === null || count === undefined) return null;
  if (count === 0) return "Ningún producto con esos códigos";
  return count === 1 ? "1 producto" : `${count} productos`;
}
