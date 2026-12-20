import { useSyncExternalStore } from "react";
import type { Database } from "./types";

export type Connection = {
  databases: Database[];
  current: Database | null;
  /** Nombre real de la base elegida, o null si no responde. */
  databaseName: string | null;
  adminEnabled: boolean;
  /** Demo pública: no se conectan otras bases. */
  demo: boolean;
};

// «Conectar otra base» desde el menú, estando ya en la pantalla Conexiones
const NEW_CONNECTION = "agente-sql:conectar-base";

export function requestNewConnection() {
  window.dispatchEvent(new Event(NEW_CONNECTION));
}

/** Llama a open cuando se pide el formulario, o si la página se abrió con #nueva. */
export function onNewConnection(open: () => void) {
  if (window.location.hash === "#nueva") {
    history.replaceState(null, "", window.location.pathname); // que recargar no lo reabra
    open();
  }
  window.addEventListener(NEW_CONNECTION, open);
  return () => window.removeEventListener(NEW_CONNECTION, open);
}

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
