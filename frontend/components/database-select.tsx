"use client";

import { DATABASE_COOKIE } from "@/lib/database-cookie";
import type { Database } from "@/lib/types";

const ONE_YEAR = 60 * 60 * 24 * 365;

function choose(name: string) {
  document.cookie = `${DATABASE_COOKIE}=${encodeURIComponent(name)}; path=/; max-age=${ONE_YEAR}; samesite=lax`;
  // Recarga completa: el chat y el diagrama abiertos son de la base anterior
  window.location.reload();
}

export function DatabaseSelect({
  databases,
  current,
}: {
  databases: Database[];
  current: string | null;
}) {
  return (
    <select
      aria-label="Base conectada"
      value={current ?? ""}
      onChange={(event) => choose(event.target.value)}
      className="rounded border border-axis bg-surface px-2 py-1 text-foreground"
    >
      {current === null && <option value="">Elegí una base</option>}
      {databases.map((database) => (
        <option key={database.name} value={database.name}>
          {database.label}
        </option>
      ))}
    </select>
  );
}
