import type { Cell } from "./types.ts";

export type Tone = "good" | "wait" | "bad" | "neutral";

const TONES: [Tone, RegExp][] = [
  ["bad", /^(anulad|cancelad|rechazad|vencid|inactiv|fallid|agotad|devuelt)/],
  ["wait", /^(pendiente|parcial|en proceso|en espera|en transito|por vencer|por pagar)/],
  ["good", /^(pagad|completad|activ|entregad|aprobad|vigente|finalizad|disponible)/],
];

export function isStatusColumn(column: string) {
  return /^(estado|estatus|status|situacion)(_|$)/i.test(column);
}

/** Un estado que no se conoce queda neutro: adivinar el color sería peor. */
export function statusTone(value: Cell): Tone {
  const text = String(value).normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
  return TONES.find(([, pattern]) => pattern.test(text))?.[0] ?? "neutral";
}
