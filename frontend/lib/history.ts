import { useSyncExternalStore } from "react";
import type { PartSql } from "./types";

/** Guarda la pregunta y su SQL en este navegador, nunca los resultados. */
export type HistoryEntry = {
  question: string;
  sql: string;
  date: string;
  database: string;
  /** Si la pregunta dio varias consultas: al repetirla se corre cada una. */
  parts?: PartSql[];
};

const KEY = "agente-sql:historial";
const MAX_ENTRIES = 50; // entre todas las bases
// Las entradas guardadas antes de tener varias bases son todas de PostgreSQL
const ORIGINAL_DATABASE = "postgresql";
const EMPTY: HistoryEntry[] = [];

const listeners = new Set<() => void>();
let cache: HistoryEntry[] | null = null;

function read(): HistoryEntry[] {
  if (cache) return cache;
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    cache = Array.isArray(stored)
      ? stored
          .filter(
            (e) =>
              typeof e?.question === "string" && typeof e?.sql === "string",
          )
          .map((e) => ({ ...e, database: e.database ?? ORIGINAL_DATABASE }))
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

/** El SQL guardado solo sirve en el motor donde corrió: cada base tiene su historial. */
export function useHistory(database: string) {
  const entries = useSyncExternalStore(subscribe, read, () => EMPTY);
  return entries.filter((e) => e.database === database);
}

export function addToHistory(
  database: string,
  question: string,
  sql: string,
  parts?: PartSql[],
) {
  // Una entrada por pregunta, con el último SQL que funcionó
  const others = read().filter(
    (e) => e.question !== question || e.database !== database,
  );
  const entry: HistoryEntry = {
    question,
    sql,
    database,
    date: new Date().toISOString(),
  };
  if (parts) entry.parts = parts.map(({ title, sql }) => ({ title, sql }));
  write([entry, ...others].slice(0, MAX_ENTRIES));
}

export function clearHistory(database: string) {
  write(read().filter((e) => e.database !== database));
}

const plain = (text: string) =>
  text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase();

/** Todas las palabras, en cualquier orden y sin importar tildes ni mayúsculas. */
export function searchHistory(entries: HistoryEntry[], query: string) {
  const words = plain(query).split(/\s+/).filter(Boolean);
  return entries.filter(({ question }) =>
    words.every((word) => plain(question).includes(word)),
  );
}
