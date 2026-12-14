import type { Cell, ColumnFormat } from "./types";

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

function formatNumber(value: number, minimum: number, maximum: number) {
  return value.toLocaleString("es-CR", {
    minimumFractionDigits: minimum,
    maximumFractionDigits: maximum,
    useGrouping: "always",
  });
}

function withSign(value: number, text: string, format: ColumnFormat, currency: string | null) {
  // El espacio duro evita que el número quede en una línea y el signo en otra
  if (format === "percent") return `${text}\u00a0%`;
  if (format !== "money" || !currency) return text;
  return value < 0 ? `-${currency}${text.slice(1)}` : `${currency}${text}`;
}

/** Abreviado (1,2 M), solo para el eje de un gráfico. */
export function formatCompact(
  value: number,
  format: ColumnFormat = "decimal",
  currency: string | null = null,
) {
  // El formato de es-CR alterna entre «10 k» y «7,5 K»
  return withSign(value, compact.format(value).replace("K", "k"), format, currency);
}

/** Los mismos formatos que usa el backend en su frase: backend/app/agent/presentation.py. */
export function formatCell(
  value: Cell,
  format: ColumnFormat = "decimal",
  currency: string | null = null,
) {
  if (value === null) return "—";
  if (typeof value === "boolean") return value ? "Sí" : "No";
  if (typeof value === "number") {
    if (format === "label") return String(value);
    const [minimum, maximum] =
      format === "integer" ? [0, 0] : format === "decimal" || format === "text" ? [0, 2] : [2, 2];
    return withSign(value, formatNumber(value, minimum, maximum), format, currency);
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
