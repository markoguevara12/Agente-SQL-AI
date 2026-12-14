import { ArrowDown, ArrowRight, ArrowUp } from "lucide-react";
import type { CSSProperties } from "react";
import { formatCompact } from "@/lib/format";
import type { ColumnFormat, Kpi } from "@/lib/types";

const TREND = {
  up: { Icon: ArrowUp, text: "Subió" },
  down: { Icon: ArrowDown, text: "Bajó" },
  flat: { Icon: ArrowRight, text: "Sin cambios:" },
};

const DIGIT = 0.54; // ancho de un dígito respecto del tamaño de la letra
const GAP = 16;
const LONG = 12; // cifras que se abrevian en celular, para que entren dos por fila

function Sparkline({ values }: { values: number[] }) {
  const low = Math.min(...values);
  const range = Math.max(...values) - low || 1;
  const points = values.map(
    (value, index) => `${(index / (values.length - 1)) * 72},${26 - ((value - low) / range) * 24}`,
  );
  return (
    <svg
      aria-hidden
      viewBox="0 0 72 28"
      className="h-7 w-10 shrink-0 overflow-visible @min-[600px]:w-16"
    >
      <polyline
        points={points.join(" ")}
        fill="none"
        stroke="var(--series-1)"
        strokeWidth={2}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function KpiCard({ kpi, short }: { kpi: Kpi; short: string }) {
  const { label, text, detail, trend, spark } = kpi;
  const tone = !trend || trend.good === null ? "" : trend.good ? "text-good" : "text-bad";
  const TrendIcon = trend && TREND[trend.direction].Icon;
  return (
    <li className="card p-4 @min-[600px]:p-5">
      <p className="card-label wrap-anywhere">{label}</p>
      <div className="mt-1.5 flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <p
          title={short === text ? undefined : text}
          className={`flex items-center gap-1 whitespace-nowrap text-(length:--figure) font-semibold leading-tight tracking-tight ${tone}`}
        >
          {trend && TrendIcon && (
            <>
              <TrendIcon aria-hidden size="0.85em" strokeWidth={2.5} className="shrink-0" />
              <span className="sr-only">{TREND[trend.direction].text}</span>
            </>
          )}
          {short === text ? (
            text
          ) : (
            <>
              <span className="hidden @min-[600px]:inline">{text}</span>
              <span className="@min-[600px]:hidden">{short}</span>
            </>
          )}
        </p>
        {spark.length > 2 && <Sparkline values={spark} />}
      </div>
      {detail && <p className="mt-1 text-xs text-muted wrap-anywhere">{detail}</p>}
    </li>
  );
}

/** Va dentro de un contenedor: se acomoda a su ancho, no al de la ventana. */
export function KpiCards({
  kpis,
  format,
  currency,
  large = false,
}: {
  kpis: Kpi[];
  format?: ColumnFormat;
  currency: string | null;
  large?: boolean;
}) {
  if (kpis.length === 0) return null;
  // El valor exacto está en la tabla
  const shorten = ({ text, value }: Kpi) =>
    !large && text.length > LONG && value !== null ? formatCompact(value, format, currency) : text;
  const longest = (toText: (kpi: Kpi) => string) =>
    Math.max(...kpis.map((kpi) => toText(kpi).length));
  const full = longest((kpi) => kpi.text);
  const wide = large ? 44 : full > 14 ? 22 : 28;
  const narrow = large ? 28 : 20;
  // La cifra no se achica ni se parte: si la tarjeta no alcanza, pasa a la fila siguiente
  const style = {
    "--wide-figure": `${wide}px`,
    "--wide-card": `${Math.max(200, full * wide * DIGIT + 42)}px`,
    "--narrow-figure": `${narrow}px`,
    "--narrow-card": `${Math.max(150, longest(shorten) * narrow * DIGIT + 34)}px`,
  } as CSSProperties;
  // Cuatro tarjetas van de a pares, para que pasen a dos filas de dos y no quede una suelta
  const groups = kpis.length === 4 ? [kpis.slice(0, 2), kpis.slice(2)] : [kpis];
  const card = "min(100%,var(--card))";
  const outer = groups.length === 2 ? `min(100%,calc(var(--card) * 2 + ${GAP}px))` : "100%";
  return (
    <div
      role="group"
      aria-label="Cifras clave"
      style={style}
      className="[--card:var(--narrow-card)] [--figure:var(--narrow-figure)] @min-[600px]:[--card:var(--wide-card)] @min-[600px]:[--figure:var(--wide-figure)]"
    >
      <div
        className="grid gap-(--gap)"
        style={{ "--gap": `${GAP}px`, gridTemplateColumns: `repeat(auto-fit, minmax(${outer}, 1fr))` } as CSSProperties}
      >
        {groups.map((group, index) => (
          <ul
            key={index}
            className="grid gap-(--gap)"
            style={{
              gridTemplateColumns: large
                ? "fit-content(100%)"
                : `repeat(auto-fit, minmax(${card}, 1fr))`,
            }}
          >
            {group.map((kpi) => (
              <KpiCard key={kpi.label} kpi={kpi} short={shorten(kpi)} />
            ))}
          </ul>
        ))}
      </div>
    </div>
  );
}
