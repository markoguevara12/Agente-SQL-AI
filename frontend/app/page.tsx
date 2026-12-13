import { Suspense } from "react";
import { connection } from "next/server";
import { Chat } from "@/components/chat";
import { API_URL } from "@/lib/backend";

async function readDatabaseName() {
  try {
    const response = await fetch(`${API_URL}/health`, { signal: AbortSignal.timeout(10_000) });
    if (!response.ok) return null;
    const health: { database: string } = await response.json();
    return health.database;
  } catch {
    return null;
  }
}

async function ConnectionStatus() {
  await connection(); // se consulta en cada visita, no durante el build
  const database = await readDatabaseName();
  return database ? (
    <p className="text-sm text-muted">
      Conectado a <span className="font-mono">{database}</span>, solo lectura
    </p>
  ) : (
    <p role="alert" className="text-sm text-danger">
      Sin conexión: revisá el backend y PostgreSQL
    </p>
  );
}

export default function Home() {
  return (
    <>
      <header className="border-b border-line">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-baseline justify-between gap-x-4 px-4 py-3">
          <h1 className="font-semibold">Agente SQL con IA</h1>
          <Suspense fallback={<p className="text-sm text-muted">Conectando…</p>}>
            <ConnectionStatus />
          </Suspense>
        </div>
      </header>
      <Chat />
    </>
  );
}
