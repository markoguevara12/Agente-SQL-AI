import { Download } from "lucide-react";
import { downloadCsv } from "@/lib/csv";
import { formatCell } from "@/lib/format";
import { isStatusColumn, statusTone } from "@/lib/status";
import type { QueryResult } from "@/lib/types";

const DATE = /^\d{4}-\d{2}/;

export function ResultTable({ result }: { result: QueryResult }) {
  const { columns, rows, titles, formats, currency } = result;
  const numeric = formats.map((format) => format !== "text" && format !== "label");
  const status = columns.map(isStatusColumn);
  return (
    <section aria-label="Tabla" className="card flex min-w-0 flex-col overflow-hidden">
      <header className="flex min-h-14 items-center justify-between gap-3 px-5 py-2.5">
        <h3 className="text-[0.9375rem] font-semibold">Detalle</h3>
        <button
          type="button"
          onClick={() => downloadCsv(columns, rows)}
          className="button-quiet shrink-0"
        >
          <Download aria-hidden size={16} strokeWidth={1.75} />
          Exportar a CSV
        </button>
      </header>
      <div
        className="max-h-96 overflow-auto"
        tabIndex={0}
        role="region"
        aria-label="Tabla de resultados"
      >
        <table className="data-table">
          <thead>
            <tr>
              {titles.map((title, index) => (
                <th
                  key={index}
                  scope="col"
                  className={`card-label whitespace-nowrap ${numeric[index] ? "text-right" : ""}`}
                >
                  {title}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, rowIndex) => (
              <tr key={rowIndex}>
                {row.map((value, index) => (
                  <td
                    key={index}
                    className={
                      numeric[index]
                        ? "whitespace-nowrap text-right tabular-nums"
                        : DATE.test(String(value))
                          ? "whitespace-nowrap"
                          : undefined
                    }
                  >
                    {status[index] && value !== null ? (
                      <span className={`status status-${statusTone(value)}`}>
                        {formatCell(value)}
                      </span>
                    ) : (
                      formatCell(value, formats[index], currency)
                    )}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
