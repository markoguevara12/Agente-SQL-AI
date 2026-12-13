"use client";

import { ChevronDown, Database as DatabaseIcon } from "lucide-react";
import { DATABASE_COOKIE } from "@/lib/database-cookie";
import { useConnection } from "./shell";

const ONE_YEAR = 60 * 60 * 24 * 365;

function choose(name: string) {
  document.cookie = `${DATABASE_COOKIE}=${encodeURIComponent(name)}; path=/; max-age=${ONE_YEAR}; samesite=lax`;
  // Recarga completa: el chat y el diagrama abiertos son de la base anterior
  window.location.reload();
}

/** Base conectada, con su motor. Suspende hasta que responde el backend. */
export function DatabaseSelect() {
  const { databases, current, databaseName } = useConnection();
  if (databases.length === 0) {
    return (
      <p role="alert" className="px-3 py-1.5 text-sm text-danger">
        Sin conexión: revisá el backend y PostgreSQL
      </p>
    );
  }
  const down = current !== null && databaseName === null;
  return (
    <div
      className={`relative inline-flex max-w-full items-center rounded-xl text-sm transition-colors duration-150 hover:bg-hover ${down ? "text-danger" : "text-muted hover:text-foreground"}`}
    >
      <DatabaseIcon
        aria-hidden
        size={16}
        strokeWidth={1.75}
        className="pointer-events-none absolute left-3"
      />
      <select
        aria-label="Base conectada"
        value={current?.name ?? ""}
        onChange={(event) => choose(event.target.value)}
        className="field-sizing-content min-w-0 appearance-none truncate rounded-xl bg-transparent py-1.5 pl-9 pr-8"
      >
        {current === null && <option value="">Elegí una base</option>}
        {databases.map(({ name, label }) => (
          <option key={name} value={name} className="bg-raised text-foreground">
            {name !== current?.name
              ? label
              : down
                ? `${label} no responde`
                : `${databaseName} · ${label}`}
          </option>
        ))}
      </select>
      <ChevronDown
        aria-hidden
        size={16}
        strokeWidth={1.75}
        className="pointer-events-none absolute right-2.5"
      />
    </div>
  );
}
