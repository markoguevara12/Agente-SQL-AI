import { Suspense } from "react";
import { connection } from "next/server";
import { API_URL } from "@/lib/api";
import { AskForm } from "./ask-form";

type Health = { status: "ok"; database: string };
type TableInfo = { name: string; rows: number };

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok) throw new Error(`${path} respondió ${response.status}`);
  return response.json();
}

async function loadStatus() {
  try {
    const [health, tables] = await Promise.all([
      getJson<Health>("/health"),
      getJson<TableInfo[]>("/tables"),
    ]);
    return { health, tables };
  } catch (error) {
    console.error("No se pudo leer el estado de la API:", error);
    return null;
  }
}

async function Status() {
  await connection(); // consulta la API en cada visita, no durante el build
  const status = await loadStatus();

  if (!status) {
    return (
      <p role="alert" className="text-red-700 dark:text-red-400">
        Sin conexión. Revisá que el backend y PostgreSQL estén corriendo y
        recargá la página.
      </p>
    );
  }

  return (
    <>
      <p className="text-green-700 dark:text-green-400">
        Conectado a <span className="font-mono">{status.health.database}</span>
      </p>
      <table className="mt-6 w-full text-left">
        <thead>
          <tr className="border-b border-foreground/30">
            <th scope="col" className="py-2 font-medium">Tabla</th>
            <th scope="col" className="py-2 text-right font-medium">Filas</th>
          </tr>
        </thead>
        <tbody>
          {status.tables.map((table) => (
            <tr key={table.name} className="border-b border-foreground/10">
              <td className="py-2 font-mono text-sm">{table.name}</td>
              <td className="py-2 text-right tabular-nums">
                {table.rows.toLocaleString("es-CR")}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

export default function Home() {
  return (
    <main className="mx-auto w-full max-w-4xl px-6 py-16">
      <h1 className="mb-8 text-2xl font-semibold">Agente SQL con IA</h1>
      <AskForm />
      <section className="mt-16 max-w-xl">
        <h2 className="mb-2 text-lg font-semibold">Estado de la base</h2>
        <Suspense fallback={<p>Consultando la base…</p>}>
          <Status />
        </Suspense>
      </section>
    </main>
  );
}
