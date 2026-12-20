import type { Cell, QueryResult } from "./types.ts";

export const MAX_BARS = 30;
export const MAX_SERIES = 8; // tamaño de la paleta validada
const MAX_PARTS = 6;
const MAX_MARKS = 60; // barras en total, contando las de cada grupo
const SHORT_LABEL = 14;
const MAX_NAMES = 3;

export type ChartKind = "area" | "line" | "donut" | "bars" | "columns" | "stacked";
export type ChartPoint = { label: string; [series: string]: string | number | null };

export type ChartSpec = {
  kind: ChartKind;
  points: ChartPoint[];
  /** Nombres visibles; en cada punto, el valor de la serie i está en la clave `s${i}`. */
  series: string[];
  /** Las etiquetas son fechas o períodos. */
  periods: boolean;
};

/** Una opción del selector: una medida, o varias que comparten unidad. */
export type Measure = { label: string; columns: number[] };

type Data = Pick<
  QueryResult,
  "columns" | "rows" | "titles" | "formats" | "additive" | "complete"
> & { others?: boolean };

const OTHERS = "Otros";

const PERIOD = /^\d{4}(-\d{2}(-\d{2}(T[\d:.]+([+-][\d:]+|Z)?)?)?)?$/;

function isPeriod(column: string, values: Cell[]) {
  if (values.every((v) => typeof v === "string")) return values.every((v) => PERIOD.test(v));
  return (
    /^(a[nñ]o|anio|year)$/i.test(column) &&
    values.every((v) => typeof v === "number" && Number.isInteger(v))
  );
}

function toText(value: Cell) {
  if (typeof value === "boolean") return value ? "Sí" : "No";
  return value === null ? "Sin dato" : String(value);
}

/** Qué papel cumple cada columna. */
function readColumns({ columns, rows, formats }: Data) {
  const measures: number[] = [];
  const periods: number[] = [];
  const names: number[] = [];
  const ids: number[] = [];
  columns.forEach((column, index) => {
    if (isPeriod(column, rows.map((row) => row[index]))) periods.push(index);
    else if (formats[index] === "label") ids.push(index);
    else if (formats[index] === "text") names.push(index);
    else measures.push(index);
  });
  // Los identificadores solo nombran la fila si no hay nada mejor
  const categories = names.length > 0 || periods.length > 0 ? names : ids;
  // Con identificador y fecha, o muchos datos de texto, cada fila es un registro (una venta
  // con su cliente, vendedor y sucursal) y no un resumen. La misma regla está en el backend.
  const isRecords = (ids.length > 0 && periods.length > 0) || names.length > MAX_NAMES;
  return { measures, periods, categories, isRecords };
}

/** Lo que se puede graficar. Primero, las medidas que comparten unidad, juntas. */
export function measureOptions(data: Data): Measure[] {
  const { measures } = readColumns(data);
  const single = measures.map((index) => ({ label: data.titles[index], columns: [index] }));
  // Colones y cantidades en un mismo eje engañan: cada unidad va por su lado
  const groups = [...new Set(measures.map((index) => data.formats[index]))]
    .map((format) => measures.filter((index) => data.formats[index] === format))
    .filter((group) => group.length > 1 && group.length <= MAX_SERIES)
    .map((group) => ({
      // Con más nombres no entra en el selector: están en la leyenda
      label:
        group.length === 2
          ? group.map((index) => data.titles[index]).join(", ")
          : `Comparar ${group.length} medidas`,
      columns: group,
    }));
  return [...groups, ...single].filter(({ columns }) => buildCharts(data, columns).length > 0);
}

/**
 * Lo que se grafica: si la base mandó el gráfico agrupado (las más grandes y el resto en
 * «Otros»), esas filas; si no, las del resultado. El navegador no agrupa ni suma filas.
 */
export function chartData<T extends Data & { chart?: { rows: Cell[][]; others: boolean } | null }>(
  result: T,
): T {
  if (!result.chart) return result;
  return { ...result, rows: result.chart.rows, complete: true, others: result.chart.others };
}

/** Los gráficos que sirven para el resultado. El primero es el que se muestra. */
export function buildCharts(data: Data, measures: number[]): ChartSpec[] {
  if (data.rows.length < 2 || measures.length === 0) return [];
  const { periods, categories, isRecords } = readColumns(data);
  if (isRecords) return [];
  if (periods.length === 1 && categories.length <= 1) {
    const charts = overTime(data, periods[0], categories[0], measures);
    if (charts.length > 0) return charts;
  }
  return categories.length > 0 ? byCategory(data, categories, measures) : [];
}

function overTime(
  { rows, titles, additive }: Data,
  period: number,
  category: number | undefined,
  measures: number[],
): ChartSpec[] {
  const table =
    category === undefined
      ? {
          series: measures.map((index) => titles[index]),
          points: rows.map((row) => toPoint(String(row[period]), measures.map((i) => row[i]))),
        }
      : measures.length === 1
        ? pivot(rows, period, category, measures[0])
        : null;
  if (!table || table.points.length < 2 || hasRepeated(table.points)) return [];
  table.points.sort((a, b) => (a.label < b.label ? -1 : 1));
  const spec = (kind: ChartKind): ChartSpec => ({ kind, ...table, periods: true });

  const single = table.series.length === 1;
  const charts = [spec(single ? "area" : "line")];
  if (table.points.length * table.series.length <= MAX_MARKS) charts.push(spec("columns"));
  // Solo las partes de un mismo total se apilan. Dos medidas distintas no lo son.
  if (category !== undefined && !single && isStackable(table, additive[measures[0]])) {
    charts.push(spec("stacked"));
  }
  return charts;
}

function byCategory(data: Data, categories: number[], measures: number[]): ChartSpec[] {
  const { rows, titles, additive, complete, others } = data;
  const [measure] = measures;
  if (categories.length === 2 && measures.length === 1) {
    const charts = crossed(rows, categories, measure, additive[measure]);
    if (charts.length > 0) return charts;
  }

  if (rows.length > MAX_BARS || rows.length * measures.length > MAX_MARKS) return [];
  const points = rows.map((row) =>
    toPoint(
      categories.slice(0, 2).map((index) => toText(row[index])).join(" · "),
      measures.map((index) => row[index]),
    ),
  );
  // Etiquetas repetidas: el gráfico mezclaría filas distintas
  if (hasRepeated(points)) return [];
  points.sort((a, b) => sortValue(b.s0) - sortValue(a.s0));
  // «Otros» junta muchas categorías: va al final aunque sume más que cada una
  const rest = others ? points.findIndex((point) => point.label === OTHERS) : -1;
  if (rest >= 0) points.push(...points.splice(rest, 1));

  const spec = (kind: ChartKind): ChartSpec => ({
    kind,
    points,
    series: measures.map((index) => titles[index]),
    periods: false,
  });
  const bars = [spec("bars"), ...(isShort(points) ? [spec("columns")] : [])];
  const isWhole =
    measures.length === 1 &&
    complete &&
    additive[measure] &&
    points.length <= MAX_PARTS &&
    points.every(({ s0 }) => typeof s0 === "number" && s0 > 0);
  return isWhole ? [spec("donut"), ...bars] : bars;
}

/** Dos dimensiones que se cruzan, como provincia y método de pago. */
function crossed(rows: Cell[][], [first, second]: number[], measure: number, additive: boolean) {
  const distinct = (index: number) => new Set(rows.map((row) => toText(row[index]))).size;
  if (distinct(first) === rows.length || distinct(second) === rows.length) return [];
  const table = pivot(rows, first, second, measure);
  if (!table || table.points.length * table.series.length > MAX_MARKS) return [];
  const total = (point: ChartPoint) =>
    table.series.reduce((sum, _, i) => sum + Number(point[`s${i}`] ?? 0), 0);
  table.points.sort((a, b) => total(b) - total(a));
  const spec = (kind: ChartKind): ChartSpec => ({ kind, ...table, periods: false });
  if (!isShort(table.points)) return [spec("bars")];
  const grouped = [spec("columns"), spec("bars")];
  return isStackable(table, additive) ? [spec("stacked"), ...grouped] : grouped;
}

function toPoint(label: string, values: Cell[]): ChartPoint {
  return { label, ...Object.fromEntries(values.map((v, i) => [`s${i}`, v as number | null])) };
}

function sortValue(value: string | number | null) {
  return typeof value === "number" ? value : -Number.MAX_VALUE; // los vacíos, al final
}

function hasRepeated(points: ChartPoint[]) {
  return new Set(points.map((p) => p.label)).size !== points.length;
}

function isShort(points: ChartPoint[]) {
  return points.length <= 12 && points.every((p) => p.label.length <= SHORT_LABEL);
}

function isStackable({ points, series }: Pick<ChartSpec, "points" | "series">, additive: boolean) {
  return additive && points.every((p) => series.every((_, i) => Number(p[`s${i}`] ?? 0) >= 0));
}

/** Una serie por cada valor de `category`, o null si no entran o falta una dimensión. */
function pivot(rows: Cell[][], axis: number, category: number, measure: number) {
  const series = [...new Set(rows.map((row) => toText(row[category])))].sort((a, b) =>
    a.localeCompare(b, "es"),
  );
  if (series.length > MAX_SERIES) return null;
  const byLabel = new Map<string, ChartPoint>();
  for (const row of rows) {
    const label = toText(row[axis]);
    const point: ChartPoint = byLabel.get(label) ?? { label };
    const key = `s${series.indexOf(toText(row[category]))}`;
    if (key in point) return null; // dos valores para el mismo punto
    point[key] = row[measure] as number | null;
    byLabel.set(label, point);
  }
  return { points: [...byLabel.values()], series };
}
