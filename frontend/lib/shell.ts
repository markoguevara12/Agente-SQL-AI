import { useSyncExternalStore } from "react";
import type { Database } from "./types";

export type Connection = {
  databases: Database[];
  current: Database | null;
  /** Nombre real de la base elegida, o null si no responde. */
  databaseName: string | null;
  adminEnabled: boolean;
};

// Menú deslizable de las pantallas angostas
let menuOpen = false;
const listeners = new Set<() => void>();

export function setMenuOpen(open: boolean) {
  menuOpen = open;
  listeners.forEach((listener) => listener());
}

export function useMenuOpen() {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => menuOpen,
    () => false,
  );
}
