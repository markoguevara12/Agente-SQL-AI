import { useSyncExternalStore } from "react";

/** Guarda la pregunta y su SQL en este navegador, nunca los resultados. */
export type HistoryEntry = { question: string; sql: string; date: string };

const KEY = "agente-sql:historial";
const MAX_ENTRIES = 50;
const EMPTY: HistoryEntry[] = [];

const listeners = new Set<() => void>();
let cache: HistoryEntry[] | null = null;

function read(): HistoryEntry[] {
  if (cache) return cache;
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    cache = Array.isArray(stored)
      ? stored.filter((e) => typeof e?.question === "string" && typeof e?.sql === "string")
      : [];
  } catch {
    cache = []; // almacenamiento bloqueado o dañado: se sigue sin historial
  }
  return cache;
}

function write(entries: HistoryEntry[]) {
  cache = entries;
  try {
    localStorage.setItem(KEY, JSON.stringify(entries));
  } catch {
    // Sin almacenamiento, el historial dura lo que dure la página
  }
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  function onStorage(event: StorageEvent) {
    if (event.key !== KEY && event.key !== null) return;
    cache = null; // cambió desde otra pestaña
    listener();
  }
  listeners.add(listener);
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", onStorage);
  };
}

export function useHistory() {
  return useSyncExternalStore(subscribe, read, () => EMPTY);
}

export function addToHistory(question: string, sql: string) {
  // Una entrada por pregunta, con el último SQL que funcionó
  const others = read().filter((e) => e.question !== question);
  const entry = { question, sql, date: new Date().toISOString() };
  write([entry, ...others].slice(0, MAX_ENTRIES));
}

export function clearHistory() {
  write([]);
}
