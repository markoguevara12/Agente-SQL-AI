/** Tarjetas en el lugar aproximado de las tablas, mientras se calcula dónde va cada una. */
const CARDS = [
  { column: 1, rows: [5, 4] },
  { column: 2, rows: [7] },
  { column: 3, rows: [4, 6, 3] },
];

export function DiagramSkeleton() {
  return (
    <div role="status" className="flex h-full items-center justify-center px-6 pb-6 pt-16">
      <span className="sr-only">Acomodando las tablas…</span>
      <div aria-hidden className="grid w-full max-w-5xl grid-cols-3 items-center gap-[8%]">
        {CARDS.map(({ column, rows }) => (
          <div key={column} className="space-y-8">
            {rows.map((count, index) => (
              <div key={index} className="overflow-hidden rounded-2xl border border-line bg-raised">
                <div className="bg-panel p-3">
                  <div className="skeleton h-3.5 w-1/2" />
                </div>
                <div className="space-y-3 p-3">
                  {Array.from({ length: count }, (_, row) => (
                    <div key={row} className="skeleton h-2.5" style={{ width: `${80 - ((row * 23) % 45)}%` }} />
                  ))}
                </div>
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}
