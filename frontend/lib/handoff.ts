// Lleva un pedido de una página a otra. No va en la URL para que un enlace compartido
// o una recarga no gasten consultas de la IA.
function createHandoff<T>() {
  let pending: T | null = null;
  return {
    send(value: T) {
      pending = value;
    },
    /** Entrega lo pendiente, si hay, una sola vez. */
    receive(handle: (value: T) => void) {
      const value = pending;
      pending = null;
      if (value !== null) handle(value);
    },
  };
}

export const questionHandoff = createHandoff<string>();
export const proposalHandoff = createHandoff<{ request: string; sql: string }>();
