import type { Metadata } from "next";
import { Suspense } from "react";
import { AdminGate } from "@/components/admin-gate";
import { AdminPanel } from "@/components/admin-panel";
import { readBackend, readDatabases } from "@/lib/backend";

export const metadata: Metadata = { title: "Administrar" };

async function LoadedPanel() {
  const [{ current }, status] = await Promise.all([
    readDatabases(),
    readBackend<{ demo?: boolean }>("/admin/status"),
  ]);
  const demo = status?.demo ?? false;
  return (
    <>
      {demo && (
        <p
          role="note"
          className="mb-2 rounded-lg border border-accent-line bg-accent/10 px-4 py-3 text-sm"
        >
          <strong className="font-semibold">Demo:</strong> lo que apruebes se ejecuta y se
          revierte. Ves el resultado, pero la base no cambia.
        </p>
      )}
      <AdminPanel current={current?.name ?? null} demo={demo} />
    </>
  );
}

export default function AdminPage() {
  return (
    <main className="h-full overflow-y-auto px-5 pb-12 pt-16 lg:px-10 lg:pt-10">
      <h1 className="mb-4 text-3xl font-medium">Administrar la base</h1>
      <Suspense fallback={<p className="text-muted">Cargando…</p>}>
        <AdminGate>
          <LoadedPanel />
        </AdminGate>
      </Suspense>
    </main>
  );
}
