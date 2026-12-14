"use client";

import { useId, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { buildChart, measureColumns, type ChartSpec } from "@/lib/chart";
import { formatCell, formatCompact, formatPeriod } from "@/lib/format";
import type { QueryResult } from "@/lib/types";

const TICK = { fill: "var(--muted)", fontSize: 12 };
const ANIMATION_MS = 450;
const CHARACTER_WIDTH = 6.5; // promedio a 12 px
const DIGIT_WIDTH = 7.5;

function shorten(text: string, length: number) {
  return text.length > length ? `${text.slice(0, length - 1)}…` : text;
}

type Format = (value: number) => string;

type TooltipEntry = { dataKey?: unknown; value?: unknown };

function ChartTooltip({
  active,
  payload,
  label,
  spec,
  format,
}: {
  active?: boolean;
  payload?: readonly TooltipEntry[];
  label?: string | number;
  spec: ChartSpec;
  format: Format;
}) {
  if (!active || !payload?.length) return null;
  const title = String(label);
  return (
    <div className="card px-3 py-2 text-sm">
      <p className="text-muted">{spec.kind === "line" ? formatPeriod(title) : title}</p>
      {payload.map((entry) => {
        const index = Number(String(entry.dataKey).slice(1));
        return (
          <p key={index} className="flex items-center gap-2">
            {spec.series.length > 1 && (
              <span className="h-0.5 w-3" style={{ background: `var(--series-${index + 1})` }} />
            )}
            <strong className="font-semibold">{format(entry.value as number)}</strong>
            <span className="text-muted">{spec.series[index]}</span>
          </p>
        );
      })}
    </div>
  );
}

function LineView({ spec, format, short }: { spec: ChartSpec; format: Format; short: Format }) {
  const gradient = useId();
  // Con varias series, los rellenos se taparían entre sí
  const single = spec.series.length === 1;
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
        <AreaChart data={spec.points} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
          <defs>
            <linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--series-1)" stopOpacity={0.22} />
              <stop offset="100%" stopColor="var(--series-1)" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid vertical={false} stroke="var(--line)" />
          <XAxis
            dataKey="label"
            tickFormatter={formatPeriod}
            tick={TICK}
            tickLine={false}
            axisLine={false}
            minTickGap={24}
          />
          <YAxis
            tickFormatter={short}
            tick={TICK}
            tickLine={false}
            axisLine={false}
            width={72}
          />
          <Tooltip
            content={(props) => <ChartTooltip {...props} spec={spec} format={format} />}
            cursor={{ stroke: "var(--axis)" }}
            isAnimationActive={false}
          />
          {spec.series.map((name, index) => (
            <Area
              type="monotone"
              key={name}
              dataKey={`s${index}`}
              stroke={`var(--series-${index + 1})`}
              strokeWidth={2}
              strokeLinecap="round"
              strokeLinejoin="round"
              fill={single ? `url(#${gradient})` : "none"}
              dot={false}
              activeDot={{ r: 4, stroke: "var(--surface)", strokeWidth: 2 }}
              animationDuration={ANIMATION_MS}
            />
          ))}
        </AreaChart>
      </ResponsiveContainer>
    </>
  );
}

function BarView({ spec, format }: { spec: ChartSpec; format: Format }) {
  const [chartWidth, setChartWidth] = useState(800);
  const longest = Math.max(...spec.points.map((point) => point.label.length));
  const axisWidth = Math.min(longest * CHARACTER_WIDTH + 16, 300, chartWidth * 0.42);
  const valueWidth =
    Math.max(...spec.points.map(({ s0 }) => (typeof s0 === "number" ? format(s0).length : 0))) *
      DIGIT_WIDTH +
    12;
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
        margin={{ top: 8, right: valueWidth, bottom: 8, left: 0 }}
      >
        {/* Cada barra lleva su valor, así que el eje de números sobra */}
        <XAxis type="number" hide />
        <YAxis
          type="category"
          dataKey="label"
          tickFormatter={(label) => shorten(String(label), labelLength)}
          tick={TICK}
          tickLine={false}
          axisLine={false}
          width={axisWidth}
          interval={0}
        />
        <Tooltip
          content={(props) => <ChartTooltip {...props} spec={spec} format={format} />}
          cursor={{ fill: "var(--hover)", opacity: 0.5 }}
          isAnimationActive={false}
        />
        <Bar
          dataKey="s0"
          fill="var(--series-1)"
          maxBarSize={20}
          radius={[0, 6, 6, 0]}
          animationDuration={ANIMATION_MS}
        >
          <LabelList
            dataKey="s0"
            position="right"
            fill="var(--foreground)"
            fontSize={12}
            formatter={(value) => (typeof value === "number" ? format(value) : "")}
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
  const { currency } = result;
  const type = result.formats[measure];
  const format = (value: number) => formatCell(value, type, currency);
  // Las cifras completas no entran en el eje: están en la tabla y al pasar el mouse
  const short = (value: number) => formatCompact(value, type, currency);

  return (
    <figure className="my-4">
      <figcaption className="mb-2 font-medium">
        {measures.length > 1 ? (
          <label className="flex items-center gap-2">
            <span className="font-normal text-muted">Gráfico de</span>
            <select
              value={measure}
              onChange={(event) => setSelected(Number(event.target.value))}
              className="field w-auto py-1"
            >
              {measures.map((index) => (
                <option key={index} value={index}>
                  {result.titles[index]}
                </option>
              ))}
            </select>
          </label>
        ) : (
          result.titles[measure]
        )}
      </figcaption>
      {spec.kind === "line" ? (
        <LineView spec={spec} format={format} short={short} />
      ) : (
        <BarView spec={spec} format={format} />
      )}
    </figure>
  );
}
