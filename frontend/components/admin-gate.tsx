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
        No hay conexión con el servidor. Probá recargar la página en un rato.
      </p>
    );
  }
  if (!status.enabled) {
    return (
      <p>El modo administrador no está activado en esta instalación.</p>
    );
  }
  return children;
}
