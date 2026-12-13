import type { Metadata } from "next";
import { Suspense } from "react";
import { connection } from "next/server";
import { RulesPanel } from "@/components/rules-panel";
import { readBackend, readDatabases } from "@/lib/backend";
import type { RuleBook } from "@/lib/types";

export const metadata: Metadata = { title: "Reglas" };

async function LoadedRules() {
  await connection();
  const [book, { current }] = await Promise.all([readBackend<RuleBook>("/rules"), readDatabases()]);
  if (!book) {
    return (
      <p role="alert" className="text-danger">
        No se pudieron leer las reglas. Revisá el backend y PostgreSQL, y recargá la página.
      </p>
    );
  }
  return (
    <>
      <p className="prose-answer mb-8 text-muted">
        Lo que la base no dice y el agente tiene que saber. Estas valen solo para{" "}
        {current?.label ?? "la base elegida"}. La regla de un producto le gana a la de su grupo.
      </p>
      <RulesPanel book={book} />
    </>
  );
}

export default function RulesPage() {
  return (
    <main className="h-full overflow-y-auto px-5 pb-12 pt-16 lg:px-10 lg:pt-10">
      <h1 className="mb-2 text-3xl font-medium">Reglas de negocio</h1>
      <Suspense fallback={<p className="text-muted">Cargando…</p>}>
        <LoadedRules />
      </Suspense>
    </main>
  );
}
