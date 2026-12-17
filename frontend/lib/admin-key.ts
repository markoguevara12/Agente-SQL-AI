import { useSyncExternalStore } from "react";

// Solo en memoria: sirve para Administrar y Conexiones, y se olvida al recargar la página.
let adminKey: string | null = null;
const listeners = new Set<() => void>();

export function setAdminKey(key: string | null) {
  adminKey = key;
  listeners.forEach((listener) => listener());
}

export function useAdminKey() {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => adminKey,
    () => null,
  );
}
