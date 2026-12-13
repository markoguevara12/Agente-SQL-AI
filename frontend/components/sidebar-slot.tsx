"use client";

import { useSyncExternalStore, type ReactNode } from "react";
import { createPortal } from "react-dom";

/** Pantallas que ponen su propio contenido en el menú, en lugar de las preguntas recientes. */
export const SLOT_PATHS = ["/explorar", "/reglas"] as const;
export const slotId = (path: string) => `menu${path.replace("/", "-")}`;

const noChanges = () => () => {};

export function SidebarSlot({
  path,
  children,
}: {
  path: (typeof SLOT_PATHS)[number];
  children: ReactNode;
}) {
  // El menú está en el layout: su lugar ya existe cuando la página se hidrata
  const target = useSyncExternalStore(
    noChanges,
    () => document.getElementById(slotId(path)),
    () => null,
  );
  return target && createPortal(children, target);
}
