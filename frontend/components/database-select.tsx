"use client";

import {
  Check,
  ChevronDown,
  Database as DatabaseIcon,
  LoaderCircle,
  Lock,
  Plus,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { messageOf, switchDatabase } from "@/lib/client";
import { ENGINES } from "@/lib/connections";
import { requestNewConnection } from "@/lib/shell";
import { ConnectInDemo } from "./demo-notice";
import { useConnection } from "./shell";

/**
 * La base en uso. Al tocarla abre la lista de las que responden y «Conectar otra base».
 * Suspende hasta que responde el backend.
 */
export function DatabaseSelect({ placement = "up" }: { placement?: "up" | "down" }) {
  const { databases, current, databaseName, demo } = useConnection();
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [switching, setSwitching] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [demoNotice, setDemoNotice] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const outside = (event: PointerEvent) => {
      if (!box.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", outside);
    return () => document.removeEventListener("pointerdown", outside);
  }, [open]);

  if (databases.length === 0 && current === null) {
    return (
      <p role="alert" className="px-3 py-1.5 text-sm text-danger">
        Sin conexión: revisá el backend y PostgreSQL
      </p>
    );
  }
  const down = current !== null && databaseName === null;
  const shown =
    current === null
      ? "Elegí una base"
      : down
        ? `${current.label} no responde`
        : `${databaseName} · ${current.label}`;

  async function choose(name: string) {
    if (name === current?.name) {
      setOpen(false);
      return;
    }
    setSwitching(name);
    setError(null);
    try {
      await switchDatabase(name);
      // Recarga completa: el chat, el historial y el diagrama abiertos son de la base anterior
      window.location.reload();
    } catch (failure) {
      setError(messageOf(failure));
      setSwitching(null);
    }
  }

  return (
    <div
      ref={box}
      className="relative max-w-full"
      onKeyDown={(event) => {
        if (event.key === "Escape" && open) {
          setOpen(false);
          toggle.current?.focus();
        }
      }}
    >
      <button
        ref={toggle}
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className={`inline-flex max-w-full items-center gap-2 rounded-xl py-1.5 pl-3 pr-2.5 text-sm transition-colors duration-150 hover:bg-hover ${down ? "text-danger" : "text-muted hover:text-foreground"}`}
      >
        <DatabaseIcon aria-hidden size={16} strokeWidth={1.75} className="shrink-0" />
        <span className="truncate">{shown}</span>
        <ChevronDown
          aria-hidden
          size={16}
          strokeWidth={1.75}
          className={`shrink-0 transition-transform duration-150 ${open ? "rotate-180" : ""}`}
        />
      </button>
      {open && (
        <div
          role="menu"
          aria-label="Bases"
          className={`absolute left-0 z-40 w-64 max-w-[calc(100vw-2rem)] rounded-xl border border-line bg-raised p-1.5 text-foreground shadow-soft ${placement === "up" ? "bottom-full mb-1" : "top-full mt-1"}`}
        >
          <p className="px-3 pb-1 pt-1.5 text-xs text-muted">Bases que responden</p>
          {databases.map(({ name, label, engine }) => (
            <button
              key={name}
              type="button"
              role="menuitemradio"
              aria-checked={name === current?.name}
              disabled={switching !== null}
              onClick={() => choose(name)}
              className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm transition-colors duration-150 hover:bg-hover disabled:opacity-60"
            >
              <span className="min-w-0 flex-1">
                <span className="block truncate">{label}</span>
                <span className="block text-xs text-muted">{ENGINES[engine].label}</span>
              </span>
              {switching === name ? (
                <LoaderCircle aria-label="Cambiando" size={16} className="shrink-0 animate-spin" />
              ) : (
                name === current?.name && (
                  <Check aria-label="En uso" size={16} strokeWidth={2} className="shrink-0" />
                )
              )}
            </button>
          ))}
          {error && (
            <p role="alert" className="px-3 py-1.5 text-sm text-danger">
              {error}
            </p>
          )}
          <div className="my-1 border-t border-line" />
          {demo ? (
            // Sin disabled: tocarlo explica por qué no está disponible
            <button
              type="button"
              role="menuitem"
              aria-disabled="true"
              onClick={() => {
                setOpen(false);
                setDemoNotice(true);
              }}
              className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm text-muted transition-colors duration-150 hover:bg-hover"
            >
              <Lock aria-hidden size={16} strokeWidth={1.75} />
              Conectar otra base
            </button>
          ) : (
            <Link
              role="menuitem"
              href="/conexiones#nueva"
              onClick={(event) => {
                setOpen(false);
                if (pathname === "/conexiones") {
                  event.preventDefault(); // ya está en la pantalla: solo abre el formulario
                  requestNewConnection();
                }
              }}
              className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm transition-colors duration-150 hover:bg-hover"
            >
              <Plus aria-hidden size={16} strokeWidth={1.75} />
              Conectar otra base
            </Link>
          )}
        </div>
      )}
      {demoNotice && (
        <ConnectInDemo
          onClose={() => {
            setDemoNotice(false);
            toggle.current?.focus(); // la opción que lo abrió ya no está
          }}
        />
      )}
    </div>
  );
}
