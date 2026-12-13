import type { Metadata } from "next";
import { Suspense } from "react";
import { connection } from "next/server";
import { Explorer } from "@/components/explorer";
import { readBackend, readDatabases } from "@/lib/backend";
import type { DatabaseSchema } from "@/lib/types";

export const metadata: Metadata = { title: "Explorar la base" };

async function LoadedExplorer() {
  await connection();
  const schema = await readBackend<DatabaseSchema>("/schema");
  if (!schema) {
    const { current } = await readDatabases();
    return (
      <p role="alert" className="p-6 text-danger max-lg:pt-16">
        {current
          ? `No se pudo leer el esquema: ${current.label} no responde. Levantala o elegí otra base.`
          : "No se pudo leer el esquema. Revisá el backend y PostgreSQL, y recargá la página."}
      </p>
    );
  }
  if (schema.tables.length === 0) return <p className="p-6 max-lg:pt-16">La base no tiene tablas.</p>;
  return <Explorer schema={schema} />;
}

export default function ExplorePage() {
  return (
    <main className="h-full">
      <h1 className="sr-only">Explorar la base</h1>
      <Suspense fallback={<p className="p-6 text-muted max-lg:pt-16">Leyendo el esquema…</p>}>
        <LoadedExplorer />
      </Suspense>
    </main>
  );
}
