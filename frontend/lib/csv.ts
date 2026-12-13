import type { Cell } from "./types.ts";

// Formato de Excel en español: separador ; y coma decimal.
const SEPARATOR = ";";

function toField(value: Cell) {
  if (value === null) return "";
  if (typeof value === "number") return String(value).replace(".", ",");
  let text = String(value);
  // Excel ejecutaría como fórmula un texto de la base que empiece así
  if (/^[=+\-@\t\r]/.test(text)) text = `'${text}`;
  return /[";\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

export function toCsv(columns: string[], rows: Cell[][]) {
  // La marca inicial hace que Excel reconozca las tildes
  return "\uFEFF" + [columns, ...rows].map((row) => row.map(toField).join(SEPARATOR)).join("\r\n");
}

export function downloadCsv(columns: string[], rows: Cell[][]) {
  const url = URL.createObjectURL(
    new Blob([toCsv(columns, rows)], { type: "text/csv;charset=utf-8" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = `resultado-${new Date().toISOString().slice(0, 10)}.csv`;
  link.click();
  URL.revokeObjectURL(url);
}
