"use client";

import {
  ChartArea,
  ChartBar,
  ChartColumn,
  ChartColumnStacked,
  ChartLine,
  ChartPie,
  type LucideIcon,
} from "lucide-react";
import { useId, useState, useSyncExternalStore, type ReactNode } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type PieLabelRenderProps,
} from "recharts";
import type { ChartKind, ChartSpec, Measure } from "@/lib/chart";
import { formatCell, formatCompact, formatPeriod } from "@/lib/format";
import type { QueryResult } from "@/lib/types";

const KINDS: Record<ChartKind, { label: string; Icon: LucideIcon }> = {
  area: { label: "Área", Icon: ChartArea },
  line: { label: "Líneas", Icon: ChartLine },
  donut: { label: "Dona", Icon: ChartPie },
  bars: { label: "Barras horizontales", Icon: ChartBar },
  columns: { label: "Barras verticales", Icon: ChartColumn },
  stacked: { label: "Barras apiladas", Icon: ChartColumnStacked },
};

const TICK = { fill: "var(--muted)", fontSize: 12 };
const CHARACTER_WIDTH = 6.5; // promedio a 12 px
const DIGIT_WIDTH = 7.5;
const HEIGHT = 300;
const NARROW = 500;
const ANIMATION_MS = 500;
const MIN_LABELED_PART = 0.07; // en las partes más finas el porcentaje no entra

type Format = (value: number) => string;
type ViewProps = { spec: ChartSpec; format: Format; short: Format; animated: boolean };

const color = (index: number) => `var(--series-${index + 1})`;
const labelOf = (spec: ChartSpec, label: string) => (spec.periods ? formatPeriod(label) : label);

function shorten(text: string, length: number) {
  return text.length > length ? `${text.slice(0, Math.max(1, length - 1))}…` : text;
}

/** Recharts anima con JavaScript: la regla de CSS para reducir movimiento no lo alcanza. */
function useMotion() {
  return useSyncExternalStore(
    (listener) => {
      const query = matchMedia("(prefers-reduced-motion: reduce)");
      query.addEventListener("change", listener);
      return () => query.removeEventListener("change", listener);
    },
    () => !matchMedia("(prefers-reduced-motion: reduce)").matches,
    () => false,
  );
}

function Dot({ index }: { index: number }) {
  return <span className="size-2.5 shrink-0 rounded-full" style={{ background: color(index) }} />;
}

function Legend({ names }: { names: string[] }) {
  if (names.length < 2) return null;
  return (
    <ul className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
      {names.map((name, index) => (
        <li key={name} className="flex items-center gap-2">
          <Dot index={index} />
          {name}
        </li>
      ))}
    </ul>
  );
}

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
  return (
    <div className="card max-w-72 px-3 py-2 text-sm">
      <p className="mb-0.5 text-xs text-muted">{labelOf(spec, String(label))}</p>
      {payload.map((entry) => {
        const index = Number(String(entry.dataKey).slice(1));
        if (typeof entry.value !== "number") return null;
        return (
          <p key={index} className="flex items-center gap-2">
            {spec.series.length > 1 && (
              <>
                <Dot index={index} />
                <span className="min-w-0 flex-1 text-muted wrap-anywhere">{spec.series[index]}</span>
              </>
            )}
            <strong className="whitespace-nowrap font-semibold">{format(entry.value)}</strong>
          </p>
        );
      })}
    </div>
  );
}

function TimeView({ spec, format, short, animated }: ViewProps) {
  const gradient = useId();
  return (
    <ResponsiveContainer width="100%" height={HEIGHT}>
      <AreaChart data={spec.points} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
        <defs>
          <linearGradient id={gradient} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color(0)} stopOpacity={0.35} />
            <stop offset="100%" stopColor={color(0)} stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid vertical={false} stroke="var(--line)" />
        <XAxis
          dataKey="label"
          tickFormatter={(label) => labelOf(spec, String(label))}
          tick={TICK}
          tickLine={false}
          axisLine={false}
          minTickGap={24}
        />
        <YAxis tickFormatter={short} tick={TICK} tickLine={false} axisLine={false} width={72} />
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
            stroke={color(index)}
            strokeWidth={2.5}
            strokeLinecap="round"
            strokeLinejoin="round"
            // Con varias series, los rellenos se taparían entre sí
            fill={spec.kind === "area" ? `url(#${gradient})` : "none"}
            dot={false}
            activeDot={{ r: 5, stroke: "var(--raised)", strokeWidth: 2 }}
            isAnimationActive={animated}
            animationDuration={ANIMATION_MS}
          />
        ))}
      </AreaChart>
    </ResponsiveContainer>
  );
}

function ColumnsView({ spec, format, short, animated }: ViewProps) {
  const [chartWidth, setChartWidth] = useState(800);
  const stacked = spec.kind === "stacked";
  // Las fechas se pueden saltear; los nombres no: si no entran, van inclinados
  const longest = Math.max(...spec.points.map((point) => point.label.length));
  const slot = (chartWidth - 80) / spec.points.length;
  const tilted = !spec.periods && longest * CHARACTER_WIDTH > slot;
  return (
    <ResponsiveContainer
      width="100%"
      height={HEIGHT}
      onResize={(width) => setChartWidth(width)}
    >
      <BarChart
        data={spec.points}
        margin={{ top: 8, right: 8, bottom: 0, left: 0 }}
        barCategoryGap="22%"
        barGap={2}
      >
        <CartesianGrid vertical={false} stroke="var(--line)" />
        <XAxis
          dataKey="label"
          tickFormatter={(label) => labelOf(spec, String(label))}
          tick={TICK}
          tickLine={false}
          axisLine={false}
          minTickGap={8}
          {...(spec.periods ? {} : { interval: 0 })}
          {...(tilted ? { angle: -40, textAnchor: "end", height: 72 } : {})}
        />
        <YAxis tickFormatter={short} tick={TICK} tickLine={false} axisLine={false} width={72} />
        <Tooltip
          content={(props) => <ChartTooltip {...props} spec={spec} format={format} />}
          cursor={{ fill: "var(--hover)", opacity: 0.5 }}
          isAnimationActive={false}
        />
        {spec.series.map((name, index) => (
          <Bar
            key={name}
            dataKey={`s${index}`}
            stackId={stacked ? "total" : undefined}
            fill={color(index)}
            // El borde del color de la tarjeta separa las partes apiladas
            stroke={stacked ? "var(--raised)" : undefined}
            strokeWidth={stacked ? 1.5 : 0}
            maxBarSize={44}
            radius={stacked && index < spec.series.length - 1 ? 0 : [6, 6, 0, 0]}
            isAnimationActive={animated}
            animationDuration={ANIMATION_MS}
          />
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}

function BarsView({ spec, format: full, short, animated }: ViewProps) {
  const [chartWidth, setChartWidth] = useState(800);
  // En pantallas angostas, la cifra completa no dejaría lugar para la barra
  const format = chartWidth < NARROW ? short : full;
  const count = spec.series.length;
  const longest = Math.max(...spec.points.map((point) => point.label.length));
  const axisWidth = Math.min(longest * CHARACTER_WIDTH + 16, 300, chartWidth * 0.38);
  const lengths = spec.points.flatMap((point) =>
    spec.series.map((_, index) => {
      const value = point[`s${index}`];
      return typeof value === "number" ? format(value).length : 0;
    }),
  );
  const valueWidth = Math.max(...lengths) * DIGIT_WIDTH + 12;
  const labelLength = Math.floor((axisWidth - 12) / CHARACTER_WIDTH);
  const barSize = count === 1 ? 20 : 14;
  return (
    <ResponsiveContainer
      width="100%"
      height={spec.points.length * (count * (barSize + 2) + 14) + 8}
      onResize={(width) => setChartWidth(width)}
    >
      <BarChart
        data={spec.points}
        layout="vertical"
        margin={{ top: 4, right: valueWidth, bottom: 4, left: 0 }}
        barGap={2}
      >
        {/* Cada barra lleva su valor, así que el eje de números sobra */}
        <XAxis type="number" hide />
        <YAxis
          type="category"
          dataKey="label"
          // Texto propio: el de Recharts parte los nombres largos en renglones que se pisan
          tick={({ x, y, payload }) => (
            <text {...TICK} x={x} y={y} dy="0.35em" textAnchor="end">
              <title>{String(payload.value)}</title>
              {shorten(String(payload.value), labelLength)}
            </text>
          )}
          tickLine={false}
          axisLine={false}
          width={axisWidth}
          interval={0}
        />
        <Tooltip
          content={(props) => <ChartTooltip {...props} spec={spec} format={full} />}
          cursor={{ fill: "var(--hover)", opacity: 0.5 }}
          isAnimationActive={false}
        />
        {spec.series.map((name, index) => (
          <Bar
            key={name}
            dataKey={`s${index}`}
            fill={color(index)}
            barSize={barSize}
            radius={[0, 6, 6, 0]}
            isAnimationActive={animated}
            animationDuration={ANIMATION_MS}
          >
            <LabelList
              dataKey={`s${index}`}
              position="right"
              fill="var(--foreground)"
              fontSize={12}
              formatter={(value) => (typeof value === "number" ? format(value) : "")}
            />
          </Bar>
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}

function DonutView({ spec, format, short, animated }: ViewProps) {
  const parts = spec.points.map((point, index) => ({
    name: point.label,
    value: Number(point.s0),
    fill: color(index),
  }));
  const total = parts.reduce((sum, part) => sum + part.value, 0);
  const share = (value: number) => formatCell((value / total) * 100, "percent");

  function partLabel(props: PieLabelRenderProps) {
    const index = props.index ?? 0;
    const part = parts[index];
    if (!part || part.value / total < MIN_LABELED_PART) return null;
    const radius = (Number(props.innerRadius) + Number(props.outerRadius)) / 2;
    const angle = (-(props.midAngle ?? 0) * Math.PI) / 180;
    return (
      <text
        x={Number(props.cx) + radius * Math.cos(angle)}
        y={Number(props.cy) + radius * Math.sin(angle)}
        textAnchor="middle"
        dominantBaseline="central"
        fontSize={12}
        fontWeight={600}
        fill={`var(--series-ink-${index + 1})`}
        pointerEvents="none"
      >
        {Math.round((part.value / total) * 100)}%
      </text>
    );
  }

  return (
    <div className="flex flex-wrap items-center justify-center gap-x-8 gap-y-4">
      <div className="relative size-60 shrink-0">
        <p className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="card-label">Total</span>
          <span className="text-xl font-semibold tracking-tight">
            {format(total).length > 11 ? short(total) : format(total)}
          </span>
        </p>
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie
              data={parts}
              dataKey="value"
              nameKey="name"
              innerRadius="62%"
              outerRadius="98%"
              startAngle={90}
              endAngle={-270}
              stroke="var(--raised)"
              strokeWidth={3}
              label={partLabel}
              labelLine={false}
              isAnimationActive={animated}
              animationDuration={ANIMATION_MS}
            />
            <Tooltip
              isAnimationActive={false}
              content={({ active, payload }) => {
                const part = active ? (payload?.[0]?.payload as (typeof parts)[number]) : null;
                return part ? (
                  <div className="card px-3 py-2 text-sm">
                    <p className="mb-0.5 text-xs text-muted">{part.name}</p>
                    <p className="whitespace-nowrap font-semibold">
                      {format(part.value)}{" "}
                      <span className="font-normal text-muted">({share(part.value)})</span>
                    </p>
                  </div>
                ) : null;
              }}
            />
          </PieChart>
        </ResponsiveContainer>
      </div>
      <ul className="min-w-52 flex-1 space-y-2.5 text-sm">
        {parts.map((part, index) => (
          <li key={part.name} className="flex items-center gap-2.5">
            <Dot index={index} />
            <span className="min-w-0 flex-1 wrap-anywhere">{part.name}</span>
            <span className="whitespace-nowrap tabular-nums text-muted">{share(part.value)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

const VIEWS: Record<ChartKind, (props: ViewProps) => ReactNode> = {
  area: TimeView,
  line: TimeView,
  donut: DonutView,
  bars: BarsView,
  columns: ColumnsView,
  stacked: ColumnsView,
};

export function ResultChart({
  result,
  options,
  measure,
  charts,
  chart,
  onMeasure,
  onKind,
}: {
  result: QueryResult;
  options: Measure[];
  measure: Measure;
  charts: ChartSpec[];
  chart: ChartSpec;
  onMeasure: (index: number) => void;
  onKind: (kind: ChartKind) => void;
}) {
  const animated = useMotion();
  const type = result.formats[measure.columns[0]];
  const { currency } = result;
  const format = (value: number) => formatCell(value, type, currency);
  // Las cifras completas no entran en el eje: están en la tabla y al pasar el mouse
  const short = (value: number) => formatCompact(value, type, currency);
  const View = VIEWS[chart.kind];

  return (
    <section aria-label="Gráfico" className="card min-w-0 p-5">
      <header className="mb-4 flex min-h-9 flex-wrap items-center justify-between gap-x-3 gap-y-2">
        {options.length > 1 ? (
          <select
            aria-label="Qué graficar"
            value={options.indexOf(measure)}
            onChange={(event) => onMeasure(Number(event.target.value))}
            className="field w-auto max-w-full py-1 text-[0.9375rem] font-semibold"
          >
            {options.map((option, index) => (
              <option key={option.label} value={index}>
                {option.label}
              </option>
            ))}
          </select>
        ) : (
          <h3 className="text-[0.9375rem] font-semibold">{measure.label}</h3>
        )}
        {charts.length > 1 && (
          <div role="group" aria-label="Tipo de gráfico" className="flex gap-1">
            {charts.map(({ kind }) => {
              const { label, Icon } = KINDS[kind];
              return (
                <button
                  key={kind}
                  type="button"
                  aria-label={label}
                  title={label}
                  aria-pressed={kind === chart.kind}
                  onClick={() => onKind(kind)}
                  className="icon-button size-9 aria-pressed:bg-hover aria-pressed:text-foreground"
                >
                  <Icon aria-hidden size={18} strokeWidth={1.75} />
                </button>
              );
            })}
          </div>
        )}
      </header>
      {chart.kind !== "donut" && <Legend names={chart.series} />}
      {/* La clave reinicia el gráfico al cambiar de tipo: sin ella, las formas se mezclan */}
      <View
        key={`${chart.kind} ${measure.label}`}
        spec={chart}
        format={format}
        short={short}
        animated={animated}
      />
    </section>
  );
}
