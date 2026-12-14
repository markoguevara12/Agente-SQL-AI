import { formatCell } from "@/lib/format";
import type { QueryResult } from "@/lib/types";

export function ResultTable({ result }: { result: QueryResult }) {
  return (
    <div
      className="card max-h-96 overflow-auto"
      tabIndex={0}
      role="region"
      aria-label="Tabla de resultados"
    >
      <table className="data-table">
        <thead>
          <tr>
            {result.titles.map((title, index) => (
              <th
                key={index}
                scope="col"
                className={`whitespace-nowrap ${
                  typeof result.rows[0]?.[index] === "number" ? "text-right" : ""
                }`}
              >
                {title}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {result.rows.map((row, rowIndex) => (
            <tr key={rowIndex}>
              {row.map((value, index) => (
                <td
                  key={index}
                  className={
                    typeof value === "number" ? "whitespace-nowrap text-right tabular-nums" : undefined
                  }
                >
                  {formatCell(value, result.formats[index], result.currency)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
