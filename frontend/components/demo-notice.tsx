"use client";

import { Info } from "lucide-react";
import { useEffect, useRef } from "react";

/** Aviso de la demo para lo que solo hace la versión local. */
export function DemoNotice({
  title,
  children,
  onClose,
}: {
  title: string;
  children: React.ReactNode;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  return (
    <dialog
      ref={dialog}
      aria-labelledby="demo-notice-title"
      onClose={onClose}
      // El fondo es parte del diálogo: un clic directo sobre él es un clic afuera
      onClick={(event) => event.target === event.currentTarget && dialog.current?.close()}
      className="card mx-auto mt-[20dvh] w-[min(28rem,calc(100vw-2rem))] p-6 text-foreground backdrop:bg-black/40"
    >
      <h2 id="demo-notice-title" className="flex items-center gap-2 font-medium">
        <Info aria-hidden size={18} strokeWidth={1.75} className="shrink-0 text-accent" />
        {title}
      </h2>
      <div className="mt-3 text-muted">{children}</div>
      <div className="mt-6 flex justify-end">
        {/* Cerrarlo antes de quitarlo devuelve el foco al botón que lo abrió */}
        <button type="button" autoFocus onClick={() => dialog.current?.close()} className="button-primary">
          Entendido
        </button>
      </div>
    </dialog>
  );
}

/** Lo que se ve al tocar «Conectar base» o «Conectar otra base» en la demo. */
export function ConnectInDemo({ onClose }: { onClose: () => void }) {
  return (
    <DemoNotice title="No disponible en la versión demo" onClose={onClose}>
      Esta versión trabaja solo con sus bases de ejemplo. Conectar tus propias bases (PostgreSQL,
      Oracle, MySQL o SQL Server) está disponible en la versión local.
    </DemoNotice>
  );
}

/** Lo que se ve al tocar «Agregar regla», «Editar» o «Borrar» en la demo. */
export function RulesInDemo({ onClose }: { onClose: () => void }) {
  return (
    <DemoNotice title="No disponible en la versión demo" onClose={onClose}>
      En esta versión las reglas de ejemplo se pueden ver y el agente las usa en sus respuestas,
      pero no se pueden cambiar. Agregar, editar y borrar reglas está disponible en la versión
      local.
    </DemoNotice>
  );
}
