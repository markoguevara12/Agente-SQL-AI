import type { PartSql } from "./types";

// Lleva un pedido de una parte de la app a otra. No va en la URL para que un enlace
// compartido o una recarga no gasten consultas de la IA.
function createHandoff<T>() {
  let pending: T | null = null;
  let listener: ((value: T) => void) | null = null;
  return {
    /** Si quien lo recibe no está en pantalla, espera a que aparezca. */
    send(value: T) {
      if (listener) listener(value);
      else pending = value;
    },
    /** Entrega lo pendiente y lo que llegue después. Devuelve cómo dejar de recibir. */
    receive(handle: (value: T) => void) {
      listener = handle;
      const value = pending;
      pending = null;
      if (value !== null) handle(value);
      return () => {
        if (listener === handle) listener = null;
      };
    },
  };
}

export type ChatRequest =
  | { kind: "new" }
  /** Con sql, se ejecuta tal cual, sin pasar por la IA. Con parts, cada una por separado. */
  | { kind: "ask"; question: string; sql: string | null; parts?: PartSql[] };

export const chatHandoff = createHandoff<ChatRequest>();
export const proposalHandoff = createHandoff<{
  request: string;
  sql: string;
}>();
