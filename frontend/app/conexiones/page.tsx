import type { Metadata } from "next";
import { connection } from "next/server";
import { Suspense } from "react";
import { ConnectionsPanel } from "@/components/connections-panel";
import { readBackend } from "@/lib/backend";

export const metadata: Metadata = { title: "Conexiones" };

/** En la demo el menú no trae hasta acá; por la dirección directa, solo el aviso. */
async function Panel() {
  await connection(); // se consulta en cada visita, no durante el build
  const status = await readBackend<{ demo?: boolean }>("/admin/status");
  if (status?.demo) {
    return (
      <p className="prose-answer text-muted">
        No disponible en la versión demo. Conectar tus propias bases (PostgreSQL, Oracle, MySQL o
        SQL Server) está disponible en la versión local.
      </p>
    );
  }
  return <ConnectionsPanel />;
}

export default function ConnectionsPage() {
  return (
    <main className="h-full overflow-y-auto px-5 pb-12 pt-16 lg:px-10 lg:pt-10">
      <h1 className="mb-2 text-3xl font-medium">Conexiones</h1>
      <Suspense fallback={<p className="text-muted">Cargando…</p>}>
        <Panel />
      </Suspense>
    </main>
  );
}
