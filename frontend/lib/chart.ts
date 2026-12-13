import { isLabelColumn } from "./format.ts";
import type { Cell } from "./types.ts";

export const MAX_BARS = 30;
export const MAX_SERIES = 8; // tamaño de la paleta validada

export type ChartPoint = { label: string; [series: string]: string | number | null };

export type ChartSpec = {
  kind: "line" | "bar";
  points: ChartPoint[];
  /** Nombres visibles; en cada punto, el valor de la serie i está en la clave `s${i}`. */
  series: string[];
};

const PERIOD = /^\d{4}(-\d{2}(-\d{2}(T[\d:.]+([+-][\d:]+|Z)?)?)?)?$/;

function columnValues(rows: Cell[][], index: number) {
  return rows.map((row) => row[index]);
}

function isNumeric(values: Cell[]) {
  return (
    values.some((v) => v !== null) &&
    values.every((v) => v === null || typeof v === "number")
  );
}

function isPeriod(column: string, values: Cell[]) {
  if (values.every((v) => typeof v === "string")) {
    return values.every((v) => PERIOD.test(v as string));
  }
  return (
    /^(a[nñ]o|anio|year)$/i.test(column) &&
    values.every((v) => typeof v === "number" && Number.isInteger(v))
  );
}

function toText(value: Cell) {
  return value === null ? "Sin dato" : String(value);
}

/** Columnas que se pueden graficar: numéricas, sin ids ni años. */
export function measureColumns(columns: string[], rows: Cell[][]) {
  return columns.flatMap((column, index) =>
    !isLabelColumn(column) && isNumeric(columnValues(rows, index)) ? [index] : [],
  );
}

/** Elige el gráfico según la forma del resultado, o null si la tabla se lee mejor sola. */
export function buildChart(
  columns: string[],
  rows: Cell[][],
  measure: number,
): ChartSpec | null {
  if (rows.length < 2) return null;

  const periods: number[] = [];
  const categories: number[] = [];
  columns.forEach((column, index) => {
    const values = columnValues(rows, index);
    if (isPeriod(column, values)) periods.push(index);
    else if (!isNumeric(values)) categories.push(index);
  });

  if (periods.length === 1 && categories.length <= 1) {
    const chart = buildLine(rows, periods[0], categories[0], measure);
    if (chart) return chart;
  }
  return categories.length > 0 ? buildBars(rows, categories, measure) : null;
}

function buildLine(
  rows: Cell[][],
  period: number,
  category: number | undefined,
  measure: number,
): ChartSpec | null {
  const series =
    category === undefined
      ? [""]
      : [...new Set(rows.map((row) => toText(row[category])))].sort((a, b) =>
          a.localeCompare(b, "es"),
        );
  if (series.length > MAX_SERIES) return null;

  const byPeriod = new Map<string, ChartPoint>();
  for (const row of rows) {
    const label = String(row[period]);
    const point: ChartPoint = byPeriod.get(label) ?? { label };
    const name = category === undefined ? "" : toText(row[category]);
    const key = `s${series.indexOf(name)}`;
    if (key in point) return null; // dos valores para el mismo punto: falta una dimensión
    point[key] = row[measure] as number | null;
    byPeriod.set(label, point);
  }
  if (byPeriod.size < 2) return null;
  const points = [...byPeriod.values()].sort((a, b) => (a.label < b.label ? -1 : 1));
  return { kind: "line", points, series };
}

function buildBars(rows: Cell[][], categories: number[], measure: number): ChartSpec | null {
  if (rows.length > MAX_BARS) return null;
  const points = rows.map((row) => ({
    label: categories.slice(0, 2).map((index) => toText(row[index])).join(" · "),
    s0: row[measure] as number | null,
  }));
  // Etiquetas repetidas: el gráfico mezclaría filas distintas
  if (new Set(points.map((p) => p.label)).size !== points.length) return null;
  return { kind: "bar", points, series: [""] };
}
