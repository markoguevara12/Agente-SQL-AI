import type { Metadata } from "next";
import { Suspense } from "react";
import { connection } from "next/server";
import { Explorer } from "@/components/explorer";
import { readBackend, readDatabases } from "@/lib/backend";
import type { DatabaseSchema } from "@/lib/types";

export const metadata: Metadata = { title: "Explorar la base · Agente SQL con IA" };

async function LoadedExplorer() {
  await connection();
  const schema = await readBackend<DatabaseSchema>("/schema");
  if (!schema) {
    const { current } = await readDatabases();
    return (
      <p role="alert" className="p-4 text-danger">
        {current
          ? `No se pudo leer el esquema: ${current.label} no responde. Levantala o elegí otra base.`
          : "No se pudo leer el esquema. Revisá el backend y PostgreSQL, y recargá la página."}
      </p>
    );
  }
  if (schema.tables.length === 0) return <p className="p-4">La base no tiene tablas.</p>;
  return <Explorer schema={schema} />;
}

export default function ExplorePage() {
  return (
    <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col px-4">
      <h1 className="sr-only">Explorar la base</h1>
      <Suspense fallback={<p className="py-6 text-muted">Leyendo el esquema…</p>}>
        <LoadedExplorer />
      </Suspense>
    </main>
  );
}
