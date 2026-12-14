"use client";

import { Menu } from "lucide-react";
import { usePathname } from "next/navigation";
import { createContext, use, useEffect, type ReactNode } from "react";
import { setMenuOpen, useMenuOpen, type Connection } from "@/lib/shell";
import { Sidebar } from "./sidebar";

const ConnectionContext = createContext<Promise<Connection> | null>(null);

/** Suspende hasta que responde el backend: usalo dentro de Suspense. */
export function useConnection() {
  const connection = use(ConnectionContext);
  if (!connection) throw new Error("useConnection va dentro de Shell");
  return use(connection);
}

export function Shell({
  connection,
  children,
}: {
  connection: Promise<Connection>;
  children: ReactNode;
}) {
  const menuOpen = useMenuOpen();
  const onDiagram = usePathname() === "/explorar";

  useEffect(() => {
    if (!menuOpen) return;
    const wide = matchMedia("(min-width: 64rem)");
    const close = () => setMenuOpen(false);
    const onKeyDown = (event: KeyboardEvent) => event.key === "Escape" && close();
    wide.addEventListener("change", close);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      wide.removeEventListener("change", close);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [menuOpen]);

  return (
    <ConnectionContext value={connection}>
      <div className="flex h-dvh overflow-hidden">
        <Sidebar open={menuOpen} />
        {menuOpen && (
          <div
            aria-hidden
            onClick={() => setMenuOpen(false)}
            className="fixed inset-0 z-30 bg-black/40 lg:hidden"
          />
        )}
        <div inert={menuOpen} className="relative min-w-0 flex-1">
          {/* Lo que pasa por debajo del botón se desvanece. El diagrama no se desplaza. */}
          {!onDiagram && (
            <div
              aria-hidden
              className="pointer-events-none absolute inset-x-0 top-0 z-10 h-16 bg-linear-to-b from-surface from-70% to-transparent lg:hidden"
            />
          )}
          <button
            type="button"
            aria-label="Abrir el menú"
            onClick={() => setMenuOpen(true)}
            className="button-quiet absolute left-3 top-3 z-20 size-10 p-0 lg:hidden"
          >
            <Menu aria-hidden size={20} strokeWidth={1.75} />
          </button>
          {children}
        </div>
      </div>
    </ConnectionContext>
  );
}
