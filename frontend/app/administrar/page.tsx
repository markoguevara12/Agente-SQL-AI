import type { Metadata } from "next";
import { Suspense } from "react";
import { connection } from "next/server";
import { AdminPanel } from "@/components/admin-panel";
import { readBackend, readDatabases } from "@/lib/backend";

export const metadata: Metadata = { title: "Administrar · Agente SQL con IA" };

async function LoadedPanel() {
  await connection();
  const status = await readBackend<{ enabled: boolean }>("/admin/status");
  if (!status) {
    return (
      <p role="alert" className="text-danger">
        No hay conexión con el backend. Revisalo y recargá la página.
      </p>
    );
  }
  if (!status.enabled) {
    return (
      <p>
        El modo administrador está desactivado. Para usarlo, poné{" "}
        <code className="font-mono text-sm">ADMIN_ENABLED=true</code> en el archivo{" "}
        <code className="font-mono text-sm">.env</code> y reiniciá el backend.
      </p>
    );
  }
  const { current } = await readDatabases();
  if (current && !current.admin) {
    return (
      <p>
        {current.label} está conectada solo para consultas. Para administrar, elegí arriba una base
        con permisos de cambio.
      </p>
    );
  }
  return <AdminPanel />;
}

export default function AdminPage() {
  return (
    <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-6">
      <h1 className="mb-4 text-lg font-semibold">Administrar la base</h1>
      <Suspense fallback={<p className="text-muted">Cargando…</p>}>
        <LoadedPanel />
      </Suspense>
    </main>
  );
}
