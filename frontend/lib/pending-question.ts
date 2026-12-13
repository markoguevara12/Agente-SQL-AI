// Lleva una pregunta del explorador al chat. No va en la URL para que un enlace
// compartido o una recarga no gasten consultas de la IA.
let pending: string | null = null;

export function setPendingQuestion(question: string) {
  pending = question;
}

/** Entrega la pregunta pendiente, si hay, una sola vez. */
export function receivePendingQuestion(handle: (question: string) => void) {
  const question = pending;
  pending = null;
  if (question) handle(question);
}
