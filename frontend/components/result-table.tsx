"use client";

import { Download } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { downloadCsv } from "@/lib/csv";
import { formatCell } from "@/lib/format";
import { statusTone } from "@/lib/status";
import { layoutColumns } from "@/lib/table-layout";
import type { QueryResult } from "@/lib/types";

const FIRST_ROWS = 10;

/** Hacia qué lados queda tabla por ver. */
function useHiddenSides() {
  const scroller = useRef<HTMLDivElement>(null);
  const [sides, setSides] = useState({ left: false, right: false });

  useEffect(() => {
    const element = scroller.current;
    if (!element) return;
    const measure = () => {
      const left = element.scrollLeft > 1;
      const right = element.scrollLeft + element.clientWidth < element.scrollWidth - 1;
      setSides((now) => (now.left === left && now.right === right ? now : { left, right }));
    };
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    observer.observe(element.firstElementChild!);
    element.addEventListener("scroll", measure, { passive: true });
    return () => {
      observer.disconnect();
      element.removeEventListener("scroll", measure);
    };
  }, []);
  return [scroller, sides] as const;
}

export function ResultTable({ result }: { result: QueryResult }) {
  const { columns, rows, titles, formats, currency } = result;
  const [showAll, setShowAll] = useState(false);
  const [scroller, hidden] = useHiddenSides();
  const layout = layoutColumns(result);
  const scrolls = hidden.left || hidden.right;
  const total = rows.length.toLocaleString("es-CR");
  return (
    <section aria-label="Tabla" className="card">
      <header className="flex min-h-14 flex-wrap items-center justify-between gap-x-3 gap-y-1 px-5 py-2.5">
        <h3 className="text-[0.9375rem] font-semibold">Detalle</h3>
        <button type="button" onClick={() => downloadCsv(columns, rows)} className="button-quiet">
          <Download aria-hidden size={16} strokeWidth={1.75} />
          Exportar a CSV
        </button>
      </header>
      <div className="relative">
        <div
          ref={scroller}
          className="overflow-x-auto overscroll-x-contain rounded-b-2xl"
          role="region"
          aria-label="Tabla de resultados"
          // Solo hace falta llegar con el teclado si hay algo que deslizar
          tabIndex={scrolls ? 0 : undefined}
        >
          <table
            className="data-table result-table"
            data-scrolls={scrolls || undefined}
            data-scrolled={hidden.left || undefined}
          >
            <thead>
              <tr>
                {titles.map((title, index) => (
                  <th
                    key={index}
                    scope="col"
                    className={`card-label align-bottom ${layout[index].numeric ? "text-right" : ""}`}
                  >
                    {title}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(showAll ? rows : rows.slice(0, FIRST_ROWS)).map((row, rowIndex) => (
                <tr key={rowIndex}>
                  {row.map((value, index) => {
                    const { numeric, status, wraps, breaksWords, minWidth } = layout[index];
                    const text = formatCell(value, formats[index], currency);
                    return (
                      <td
                        key={index}
                        className={`${breaksWords ? "wrap-anywhere" : wraps ? "" : "whitespace-nowrap"} ${numeric ? "text-right tabular-nums" : ""}`}
                      >
                        {/* El ancho mínimo evita una palabra por renglón */}
                        <div style={wraps ? { minWidth } : undefined}>
                          {status && value !== null ? (
                            <span className={`status status-${statusTone(value)}`}>{text}</span>
                          ) : (
                            text
                          )}
                        </div>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {hidden.right && (
          <div
            aria-hidden
            className="pointer-events-none absolute inset-y-0 right-0 w-8 rounded-br-2xl bg-linear-to-l from-(--edge-shadow) to-transparent"
          />
        )}
      </div>
      {rows.length > FIRST_ROWS && (
        <div className="flex justify-center border-t border-line p-2">
          <button
            type="button"
            aria-expanded={showAll}
            onClick={() => setShowAll(!showAll)}
            className="rounded-xl px-4 py-2 text-sm font-medium transition-colors duration-150 hover:bg-hover"
          >
            {showAll ? `Ver solo las primeras ${FIRST_ROWS}` : `Ver todas (${total})`}
          </button>
        </div>
      )}
    </section>
  );
}
