import { ArrowDown, ArrowRight, ArrowUp } from "lucide-react";
import type { CSSProperties } from "react";
import { formatCompact } from "@/lib/format";
import type { ColumnFormat, Kpi } from "@/lib/types";

const TREND = {
  up: { Icon: ArrowUp, text: "Subió" },
  down: { Icon: ArrowDown, text: "Bajó" },
  flat: { Icon: ArrowRight, text: "Sin cambios:" },
};

const DIGIT = 0.6; // ancho de un dígito respecto del tamaño de la letra
const TREND_SIZE = "clamp(18px, 1.6vw, 24px)"; // al lado lleva la mini línea
const LONG = 12; // cifras que no entran en media pantalla de celular

function Sparkline({ values }: { values: number[] }) {
  const low = Math.min(...values);
  const range = Math.max(...values) - low || 1;
  const points = values.map(
    (value, index) => `${(index / (values.length - 1)) * 72},${26 - ((value - low) / range) * 24}`,
  );
  return (
    <svg aria-hidden viewBox="0 0 72 28" className="h-7 w-16 shrink-0 overflow-visible max-sm:w-10">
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

type CardProps = {
  kpi: Kpi;
  large: boolean;
  short: string;
  /** Tamaño de la letra, igual para toda la fila: en pantallas anchas y en celular. */
  sizes: [wide: string, narrow: string];
};

function KpiCard({ kpi, large, short, sizes }: CardProps) {
  const { label, text, detail, trend, spark } = kpi;
  const tone = !trend || trend.good === null ? "" : trend.good ? "text-good" : "text-bad";
  const [wide, narrow] = trend ? [TREND_SIZE, TREND_SIZE] : sizes;
  const TrendIcon = trend && TREND[trend.direction].Icon;
  return (
    <li className={`card min-w-0 p-4 sm:p-5 ${large ? "w-full max-w-md" : ""}`}>
      <p className="card-label truncate" title={label}>
        {label}
      </p>
      <div className="mt-1.5 flex items-center justify-between gap-3">
        <p
          className={trend ? "min-w-0 flex-1" : "@container min-w-0 flex-1"}
          title={short === text ? undefined : text}
        >
          <span
            className={`flex items-center gap-1 whitespace-nowrap font-semibold text-(length:--narrow) leading-tight tracking-tight sm:text-(length:--wide) ${tone}`}
            style={{ "--wide": wide, "--narrow": narrow } as CSSProperties}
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
                <span className="max-sm:hidden">{text}</span>
                <span className="sm:hidden">{short}</span>
              </>
            )}
          </span>
        </p>
        {spark.length > 2 && <Sparkline values={spark} />}
      </div>
      {detail && (
        <p className="mt-1 line-clamp-2 text-xs text-muted" title={detail}>
          {detail}
        </p>
      )}
    </li>
  );
}

const COLUMNS = ["", "", "", "lg:grid-cols-3", "lg:grid-cols-4"];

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
  // En celular van de a dos, y las cifras largas se abrevian. El valor exacto está en la tabla.
  const shorten = ({ text, value }: Kpi) =>
    !large && text.length > LONG && value !== null ? formatCompact(value, format, currency) : text;
  // Las cifras van enteras: si la tarjeta es angosta, baja el tamaño de la letra
  const fit = (toText: (kpi: Kpi) => string) => {
    const longest = Math.max(1, ...kpis.map((kpi) => (kpi.trend ? 0 : toText(kpi).length)));
    return `min(${large ? 44 : 28}px, ${100 / (longest * DIGIT)}cqi)`;
  };
  const sizes: CardProps["sizes"] = [fit((kpi) => kpi.text), fit(shorten)];
  return (
    <ul
      aria-label="Cifras clave"
      className={large ? "flex" : `grid grid-cols-2 gap-3 sm:gap-4 ${COLUMNS[kpis.length] ?? ""}`}
    >
      {kpis.map((kpi) => (
        <KpiCard key={kpi.label} kpi={kpi} large={large} short={shorten(kpi)} sizes={sizes} />
      ))}
    </ul>
  );
}
