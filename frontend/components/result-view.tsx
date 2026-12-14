"use client";

import { useState } from "react";
import { buildCharts, measureOptions, type ChartKind } from "@/lib/chart";
import type { QueryResult } from "@/lib/types";
import { KpiCards } from "./kpi-cards";
import { ResultChart } from "./result-chart";
import { ResultTable } from "./result-table";

const SHORT_ROWS = 8;

/** Una fila en la que todo lo que hay ya está en las tarjetas. */
export function isSingleFigure({ rows, kpis, formats }: QueryResult) {
  const names = formats.filter((format) => format === "text" || format === "label").length;
  return rows.length === 1 && kpis.flat().length > 0 && names <= 1;
}

export function ResultView({ result }: { result: QueryResult }) {
  const options = measureOptions(result);
  const [selected, setSelected] = useState(0);
  const [kind, setKind] = useState<ChartKind | null>(null);

  if (isSingleFigure(result)) {
    const kpis = result.kpis.flat();
    return <KpiCards kpis={kpis} currency={result.currency} large={kpis.length === 1} />;
  }

  const measure = options[selected] ?? options[0];
  const charts = measure ? buildCharts(result, measure.columns) : [];
  const chart = charts.find((spec) => spec.kind === kind) ?? charts[0];
  // Las tarjetas hablan de una sola medida: la primera de las graficadas
  const column = measure?.columns[0] ?? result.kpis.findIndex((cards) => cards.length > 0);
  const kpis = result.kpis[column] ?? [];
  const severalMeasures = result.kpis.filter((cards) => cards.length > 0).length > 1;

  const sideBySide =
    chart !== undefined &&
    !chart.periods &&
    result.rows.length <= SHORT_ROWS &&
    result.columns.length <= 3;
  return (
    <div className="space-y-4">
      {severalMeasures && kpis.length > 0 && (
        <p className="card-label">{result.titles[column]}</p>
      )}
      <KpiCards kpis={kpis} format={result.formats[column]} currency={result.currency} />
      <div
        className={`grid gap-4 ${sideBySide ? "xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]" : ""}`}
      >
        {chart && (
          <ResultChart
            result={result}
            options={options}
            measure={measure}
            charts={charts}
            chart={chart}
            onMeasure={setSelected}
            onKind={setKind}
          />
        )}
        <ResultTable result={result} />
      </div>
    </div>
  );
}
