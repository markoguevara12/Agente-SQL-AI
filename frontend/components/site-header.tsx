import { Suspense } from "react";
import { connection } from "next/server";
import { readBackend } from "@/lib/backend";
import { NavLinks } from "./nav-links";

async function ConnectionStatus() {
  await connection(); // se consulta en cada visita, no durante el build
  const health = await readBackend<{ database: string }>("/health");
  return health ? (
    <p className="text-sm text-muted">
      Conectado a <span className="font-mono">{health.database}</span>, solo lectura
    </p>
  ) : (
    <p role="alert" className="text-sm text-danger">
      Sin conexión: revisá el backend y PostgreSQL
    </p>
  );
}

export function SiteHeader() {
  return (
    <header className="border-b border-line">
      <div className="mx-auto flex w-full max-w-7xl flex-wrap items-baseline gap-x-6 gap-y-1 px-4 py-3">
        <p className="font-semibold">Agente SQL con IA</p>
        <NavLinks />
        <div className="sm:ml-auto">
          <Suspense fallback={<p className="text-sm text-muted">Conectando…</p>}>
            <ConnectionStatus />
          </Suspense>
        </div>
      </div>
    </header>
  );
}
