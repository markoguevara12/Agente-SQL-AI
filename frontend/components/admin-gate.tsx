import { connection } from "next/server";
import type { ReactNode } from "react";
import { readBackend } from "@/lib/backend";

/** Muestra su contenido solo si el modo administrador está activado. La clave se pide aparte. */
export async function AdminGate({ children }: { children: ReactNode }) {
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
  return children;
}
