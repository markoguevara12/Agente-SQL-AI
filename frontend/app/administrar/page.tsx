import type { Metadata } from "next";
import { Suspense } from "react";
import { AdminGate } from "@/components/admin-gate";
import { AdminPanel } from "@/components/admin-panel";
import { readDatabases } from "@/lib/backend";

export const metadata: Metadata = { title: "Administrar" };

async function LoadedPanel() {
  const { current } = await readDatabases();
  if (current && !current.admin) {
    return (
      <p>
        {current.label} está conectada solo para consultas. Para administrar, elegí en el menú una
        base con permisos de cambio.
      </p>
    );
  }
  return <AdminPanel />;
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
