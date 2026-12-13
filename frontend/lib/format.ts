import type { Cell } from "./types";

const MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "set", "oct", "nov", "dic"];

const compact = new Intl.NumberFormat("es-CR", {
  notation: "compact",
  maximumFractionDigits: 1,
  useGrouping: "always",
});

/** Años e identificadores son números que no se suman ni llevan separador de miles. */
export function isLabelColumn(column: string) {
  return /^(id|.+_id|a[nñ]o|anio|year)$/i.test(column);
}

export function formatCompact(value: number) {
  // El formato de es-CR alterna entre «10 k» y «7,5 K»
  return compact.format(value).replace("K", "k");
}

export function formatCell(value: Cell, column = "") {
  if (value === null) return "—";
  if (typeof value === "boolean") return value ? "Sí" : "No";
  if (typeof value === "number") {
    return isLabelColumn(column) ? String(value) : value.toLocaleString("es-CR");
  }
  return value
    .replace(/^(\d{4}-\d{2}-\d{2})T00:00:00$/, "$1")
    .replace(/^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2}:\d{2}).*$/, "$1 $2");
}

export function formatPeriod(value: string) {
  const [, year, month, day] = value.match(/^(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?/) ?? [];
  if (!year) return value;
  if (!month) return year;
  const name = MONTHS[Number(month) - 1] ?? month;
  return day ? `${Number(day)} ${name} ${year}` : `${name} ${year}`;
}

/** total_vendido → Total vendido */
export function formatColumn(column: string) {
  const text = column.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}
