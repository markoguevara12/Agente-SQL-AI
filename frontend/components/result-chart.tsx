"use client";

import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { buildChart, measureColumns, type ChartSpec } from "@/lib/chart";
import { formatCell, formatColumn, formatCompact, formatPeriod } from "@/lib/format";
import type { QueryResult } from "@/lib/types";

const TICK = { fill: "var(--muted)", fontSize: 12 };
const CHARACTER_WIDTH = 6.5; // promedio a 12 px

function shorten(text: string, length: number) {
  return text.length > length ? `${text.slice(0, length - 1)}…` : text;
}

type TooltipEntry = { dataKey?: unknown; value?: unknown };

function ChartTooltip({
  active,
  payload,
  label,
  spec,
}: {
  active?: boolean;
  payload?: readonly TooltipEntry[];
  label?: string | number;
  spec: ChartSpec;
}) {
  if (!active || !payload?.length) return null;
  const title = String(label);
  return (
    <div className="rounded border border-line bg-surface px-3 py-2 text-sm shadow-sm">
      <p className="text-muted">{spec.kind === "line" ? formatPeriod(title) : title}</p>
      {payload.map((entry) => {
        const index = Number(String(entry.dataKey).slice(1));
        return (
          <p key={index} className="flex items-center gap-2">
            {spec.series.length > 1 && (
              <span className="h-0.5 w-3" style={{ background: `var(--series-${index + 1})` }} />
            )}
            <strong className="font-semibold">{formatCell(entry.value as number)}</strong>
            <span className="text-muted">{spec.series[index]}</span>
          </p>
        );
      })}
    </div>
  );
}

function LineView({ spec }: { spec: ChartSpec }) {
  return (
    <>
      {spec.series.length > 1 && (
        <ul className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
          {spec.series.map((name, index) => (
            <li key={name} className="flex items-center gap-2">
              <span className="h-0.5 w-4" style={{ background: `var(--series-${index + 1})` }} />
              {name}
            </li>
          ))}
        </ul>
      )}
      <ResponsiveContainer width="100%" height={300}>
        <LineChart data={spec.points} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke="var(--line)" />
          <XAxis
            dataKey="label"
            tickFormatter={formatPeriod}
            tick={TICK}
            tickLine={false}
            axisLine={{ stroke: "var(--axis)" }}
            minTickGap={24}
          />
          <YAxis
            tickFormatter={formatCompact}
            tick={TICK}
            tickLine={false}
            axisLine={false}
            width={64}
          />
          <Tooltip
            content={(props) => <ChartTooltip {...props} spec={spec} />}
            cursor={{ stroke: "var(--axis)" }}
            isAnimationActive={false}
          />
          {spec.series.map((name, index) => (
            <Line
              key={name}
              dataKey={`s${index}`}
              stroke={`var(--series-${index + 1})`}
              strokeWidth={2}
              strokeLinecap="round"
              strokeLinejoin="round"
              dot={false}
              activeDot={{ r: 4, stroke: "var(--surface)", strokeWidth: 2 }}
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </>
  );
}

function BarView({ spec }: { spec: ChartSpec }) {
  const [chartWidth, setChartWidth] = useState(800);
  const longest = Math.max(...spec.points.map((point) => point.label.length));
  const axisWidth = Math.min(longest * CHARACTER_WIDTH + 16, 300, chartWidth * 0.42);
  const labelLength = Math.floor((axisWidth - 12) / CHARACTER_WIDTH);
  return (
    <ResponsiveContainer
      width="100%"
      height={spec.points.length * 32 + 16}
      onResize={(width) => setChartWidth(width)}
    >
      <BarChart
        data={spec.points}
        layout="vertical"
        margin={{ top: 8, right: 64, bottom: 8, left: 0 }}
      >
        {/* Cada barra lleva su valor, así que el eje de números sobra */}
        <XAxis type="number" hide />
        <YAxis
          type="category"
          dataKey="label"
          tickFormatter={(label) => shorten(String(label), labelLength)}
          tick={TICK}
          tickLine={false}
          axisLine={{ stroke: "var(--axis)" }}
          width={axisWidth}
          interval={0}
        />
        <Tooltip
          content={(props) => <ChartTooltip {...props} spec={spec} />}
          cursor={{ fill: "var(--line)", opacity: 0.5 }}
          isAnimationActive={false}
        />
        <Bar
          dataKey="s0"
          fill="var(--series-1)"
          maxBarSize={20}
          radius={[0, 4, 4, 0]}
          isAnimationActive={false}
        >
          <LabelList
            dataKey="s0"
            position="right"
            fill="var(--foreground)"
            fontSize={12}
            formatter={(value) => (typeof value === "number" ? formatCompact(value) : "")}
          />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function ResultChart({ result }: { result: QueryResult }) {
  const measures = measureColumns(result.columns, result.rows);
  const [selected, setSelected] = useState<number | null>(null);
  const measure = selected !== null && measures.includes(selected) ? selected : measures[0];
  if (measure === undefined) return null;
  const spec = buildChart(result.columns, result.rows, measure);
  if (!spec) return null;

  return (
    <figure className="my-4">
      <figcaption className="mb-2 font-medium">
        {measures.length > 1 ? (
          <label className="flex items-center gap-2">
            <span className="font-normal text-muted">Gráfico de</span>
            <select
              value={measure}
              onChange={(event) => setSelected(Number(event.target.value))}
              className="rounded border border-axis bg-surface px-2 py-1"
            >
              {measures.map((index) => (
                <option key={index} value={index}>
                  {formatColumn(result.columns[index])}
                </option>
              ))}
            </select>
          </label>
        ) : (
          formatColumn(result.columns[measure])
        )}
      </figcaption>
      {spec.kind === "line" ? <LineView spec={spec} /> : <BarView spec={spec} />}
    </figure>
  );
}
