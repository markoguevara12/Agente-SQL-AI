"use client";

import { useState } from "react";
import { buildCharts, chartData, measureOptions, type ChartKind } from "@/lib/chart";
import { tableWidth } from "@/lib/table-layout";
import type { QueryResult } from "@/lib/types";
import { KpiCards } from "./kpi-cards";
import { ResultChart } from "./result-chart";
import { ResultTable } from "./result-table";

const SHORT_ROWS = 8;
const SHORT_COLUMNS = 4;
const HALF = 430; // px: menos de la mitad de los 900 desde los que van lado a lado

/** Una fila en la que todo lo que hay ya está en las tarjetas. */
export function isSingleFigure({ rows, kpis, formats }: QueryResult) {
  const names = formats.filter((format) => format === "text" || format === "label").length;
  return rows.length === 1 && kpis.flat().length > 0 && names <= 1;
}

export function ResultView({ result }: { result: QueryResult }) {
  // Con muchas categorías, el gráfico usa las filas que agrupó la base, con «Otros»
  const plotted = chartData(result);
  const options = measureOptions(plotted);
  const [selected, setSelected] = useState(0);
  const [kind, setKind] = useState<ChartKind | null>(null);

  if (isSingleFigure(result)) {
    const kpis = result.kpis.flat();
    return (
      <div className="@container">
        <KpiCards kpis={kpis} currency={result.currency} large={kpis.length === 1} />
      </div>
    );
  }

  const measure = options[selected] ?? options[0];
  const charts = measure ? buildCharts(plotted, measure.columns) : [];
  const chart = charts.find((spec) => spec.kind === kind) ?? charts[0];
  // Las tarjetas hablan de una sola medida: la primera de las graficadas
  const column = measure?.columns[0] ?? result.kpis.findIndex((cards) => cards.length > 0);
  const kpis = result.kpis[column] ?? [];
  const severalMeasures = result.kpis.filter((cards) => cards.length > 0).length > 1;

  // Ante la duda, la tabla va abajo, a todo el ancho
  const sideBySide =
    chart !== undefined &&
    !chart.periods &&
    result.rows.length <= SHORT_ROWS &&
    result.columns.length <= SHORT_COLUMNS &&
    tableWidth(result) <= HALF;
  return (
    <div className="@container space-y-4">
      {severalMeasures && kpis.length > 0 && (
        <p className="card-label">{result.titles[column]}</p>
      )}
      <KpiCards kpis={kpis} format={result.formats[column]} currency={result.currency} />
      <div
        // La tabla toma todo el ancho que pide y el gráfico se queda con el resto
        className={`grid grid-cols-[minmax(0,1fr)] gap-4 ${sideBySide ? "@min-[900px]:grid-cols-[minmax(0,1fr)_minmax(40%,max-content)]" : ""}`}
      >
        {chart && (
          <div className="min-w-0 space-y-1">
            <ResultChart
              result={plotted}
              options={options}
              measure={measure}
              charts={charts}
              chart={chart}
              onMeasure={setSelected}
              onKind={setKind}
            />
            {result.chart?.others && (
              <p className="text-sm text-muted">
                Las {result.chart.rows.length - 1} más grandes; el resto, sumado en «Otros».
              </p>
            )}
          </div>
        )}
        <ResultTable result={result} />
      </div>
    </div>
  );
}
