import { formatCell, formatColumn } from "@/lib/format";
import type { QueryResult } from "@/lib/types";

export function ResultTable({ result }: { result: QueryResult }) {
  return (
    <div
      className="max-h-96 overflow-auto rounded border border-line"
      tabIndex={0}
      role="region"
      aria-label="Tabla de resultados"
    >
      <table className="w-full text-left text-sm">
        <thead className="sticky top-0 bg-surface shadow-[0_1px_0_var(--axis)]">
          <tr>
            {result.columns.map((column, index) => (
              <th
                key={index}
                scope="col"
                className={`whitespace-nowrap px-3 py-2 font-medium ${
                  typeof result.rows[0]?.[index] === "number" ? "text-right" : ""
                }`}
              >
                {formatColumn(column)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {result.rows.map((row, rowIndex) => (
            <tr key={rowIndex} className="border-t border-line">
              {row.map((value, index) => (
                <td
                  key={index}
                  className={`px-3 py-2 ${typeof value === "number" ? "text-right tabular-nums" : ""}`}
                >
                  {formatCell(value, result.columns[index])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
