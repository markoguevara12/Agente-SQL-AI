"use client";

import {
  Cable,
  ChevronDown,
  Ellipsis,
  Lock,
  Moon,
  Network,
  PanelLeft,
  Plus,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Sun,
  Trash2,
  X,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { chatHandoff } from "@/lib/handoff";
import { clearHistory, useHistory, type HistoryEntry } from "@/lib/history";
import { toggleSidebar, toggleTheme } from "@/lib/preferences";
import { setMenuOpen } from "@/lib/shell";
import AvatarPixel from "./avatar-pixel";
import { DatabaseSelect } from "./database-select";
import { ConnectInDemo } from "./demo-notice";
import { SearchDialog } from "./search-dialog";
import { useConnection } from "./shell";
import { SLOT_PATHS, slotId } from "./sidebar-slot";

const ADMIN_PATH = "/administrar";
const ICON = { "aria-hidden": true, size: 20, strokeWidth: 1.75, className: "shrink-0" } as const;

function NavLink({
  href,
  label,
  Icon,
  onClick,
}: {
  href: string;
  label: string;
  Icon: LucideIcon;
  onClick?: () => void;
}) {
  const current = usePathname() === href;
  return (
    <Link
      href={href}
      title={label}
      aria-label={label}
      aria-current={current ? "page" : undefined}
      onClick={() => {
        setMenuOpen(false);
        onClick?.();
      }}
      className="menu-item"
    >
      <Icon {...ICON} />
      <span className="collapsed:hidden">{label}</span>
    </Link>
  );
}

const CONNECTIONS = { href: "/conexiones", label: "Conexiones", Icon: Cable } as const;

/** En la demo se ve apagada, pero tocarla explica por qué: no abre la pantalla. */
function ConnectionsLink() {
  const { demo } = useConnection();
  const [notice, setNotice] = useState(false);
  if (!demo) return <NavLink {...CONNECTIONS} />;
  return (
    <>
      <button
        type="button"
        title="Conexiones: no disponible en la versión demo"
        aria-disabled="true"
        onClick={() => setNotice(true)}
        className="menu-item text-muted"
      >
        <Lock {...ICON} />
        <span className="collapsed:hidden">Conexiones</span>
      </button>
      {notice && <ConnectInDemo onClose={() => setNotice(false)} />}
    </>
  );
}

function AdminLink() {
  return useConnection().adminEnabled ? (
    <NavLink href={ADMIN_PATH} label="Administrar" Icon={ShieldCheck} />
  ) : null;
}

/** Cierra los <details> que hacen de menú al hacer clic afuera o con Escape. */
function useDismiss() {
  const ref = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const close = (event: Event) => {
      const details = ref.current;
      if (!details?.open) return;
      const outside = !details.contains(event.target as Node);
      if (event instanceof KeyboardEvent ? event.key === "Escape" : outside) details.open = false;
    };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", close);
    };
  }, []);
  return ref;
}

function Recent({ onPick }: { onPick: (entry: HistoryEntry) => void }) {
  const database = useConnection().current?.name ?? "";
  const history = useHistory(database);
  const [open, setOpen] = useState(true);
  const menu = useDismiss();
  return (
    <section aria-label="Preguntas recientes">
      <div className="sticky top-0 z-10 flex items-center justify-between bg-panel py-1">
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="flex items-center gap-1 rounded-xl px-3 py-1 text-xs font-medium text-muted transition-colors duration-150 hover:text-foreground"
        >
          Recientes
          <ChevronDown
            aria-hidden
            size={14}
            className={`transition-transform duration-150 ${open ? "" : "-rotate-90"}`}
          />
        </button>
        {history.length > 0 && (
          <details ref={menu} className="relative">
            <summary
              aria-label="Opciones de las preguntas recientes"
              className="flex size-8 list-none items-center justify-center rounded-xl text-muted transition-colors duration-150 hover:bg-hover hover:text-foreground"
            >
              <Ellipsis aria-hidden size={18} strokeWidth={1.75} />
            </summary>
            <div className="card appear absolute right-0 top-9 p-1">
              <button
                type="button"
                onClick={() => clearHistory(database)}
                className="flex items-center gap-2 whitespace-nowrap rounded-xl px-3 py-2 text-sm text-danger transition-colors duration-150 hover:bg-hover"
              >
                <Trash2 aria-hidden size={16} strokeWidth={1.75} />
                Borrar historial
              </button>
            </div>
          </details>
        )}
      </div>
      {open &&
        (history.length === 0 ? (
          <p className="px-3 py-1 text-sm text-muted">
            Tus preguntas se guardan en este navegador.
          </p>
        ) : (
          <ul className="appear">
            {history.map((entry) => (
              <li key={`${entry.date}${entry.question}`}>
                <button
                  type="button"
                  title={entry.question}
                  onClick={() => onPick(entry)}
                  className="w-full truncate rounded-xl px-3 py-2 text-left text-sm transition-colors duration-150 hover:bg-hover"
                >
                  {entry.question}
                </button>
              </li>
            ))}
          </ul>
        ))}
    </section>
  );
}

function AccessMode() {
  const { adminEnabled } = useConnection();
  const inAdmin = usePathname() === ADMIN_PATH && adminEnabled;
  // El panel trabaja con otro usuario de la base, que sí puede modificarla
  return (
    <div className="flex min-w-0 flex-1 items-center gap-2 pl-3 pr-1 text-sm collapsed:hidden">
      <p className="flex-1 whitespace-nowrap leading-tight">
        {inAdmin ? "Modo administrador" : "Modo consulta"}
        <span className="block text-xs text-muted">
          {inAdmin ? "con permisos de cambio" : "solo lectura"}
        </span>
      </p>
      {adminEnabled && !inAdmin && (
        <Link
          href={ADMIN_PATH}
          onClick={() => setMenuOpen(false)}
          className="button-quiet px-2 py-1 text-xs"
        >
          Administrador
        </Link>
      )}
    </div>
  );
}

export function Sidebar({ open }: { open: boolean }) {
  const pathname = usePathname();
  const router = useRouter();
  const [searching, setSearching] = useState(false);
  const closeButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (open) closeButton.current?.focus();
  }, [open]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() !== "k" || !(event.ctrlKey || event.metaKey)) return;
      event.preventDefault(); // en algunos navegadores, Ctrl+K va a la barra de direcciones
      setSearching(true);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  function rerun({ question, sql, parts }: HistoryEntry) {
    setSearching(false);
    setMenuOpen(false);
    chatHandoff.send({ kind: "ask", question, sql, parts });
    router.push("/");
  }

  return (
    <aside
      aria-label="Menú"
      className={`z-40 flex w-72 shrink-0 flex-col border-r border-line bg-panel transition-[translate,visibility,width] duration-200 max-lg:fixed max-lg:inset-y-0 max-lg:left-0 collapsed:w-[4.5rem] ${open ? "" : "max-lg:invisible max-lg:-translate-x-full"}`}
    >
      <div className="flex items-center gap-1 px-3 pb-2 pt-3 collapsed:flex-col">
        <p className="flex min-w-0 flex-1 items-center gap-1">
          <span aria-hidden className="shrink-0">
            <AvatarPixel size={46} />
          </span>
          <span className="truncate font-serif text-lg font-semibold collapsed:sr-only">
            MG Assistant
          </span>
        </p>
        <button
          type="button"
          aria-label="Contraer o expandir el menú"
          title="Contraer o expandir el menú"
          onClick={toggleSidebar}
          className="icon-button max-lg:hidden"
        >
          <PanelLeft {...ICON} />
        </button>
        <button
          ref={closeButton}
          type="button"
          aria-label="Cerrar el menú"
          onClick={() => setMenuOpen(false)}
          className="icon-button lg:hidden"
        >
          <X {...ICON} />
        </button>
      </div>

      <nav aria-label="Principal" className="space-y-0.5 px-3">
        <NavLink
          href="/"
          label="Nueva pregunta"
          Icon={Plus}
          onClick={() => chatHandoff.send({ kind: "new" })}
        />
        <button
          type="button"
          title="Buscar"
          aria-label="Buscar en el historial"
          onClick={() => setSearching(true)}
          className="menu-item"
        >
          <Search {...ICON} />
          <span className="collapsed:hidden">Buscar</span>
          <kbd className="ml-auto font-sans text-xs text-muted collapsed:hidden max-lg:hidden">
            Ctrl+K
          </kbd>
        </button>
        <NavLink href="/explorar" label="Explorar la base" Icon={Network} />
        <NavLink href="/reglas" label="Reglas" Icon={SlidersHorizontal} />
        <Suspense fallback={<NavLink {...CONNECTIONS} />}>
          <ConnectionsLink />
        </Suspense>
        <Suspense>
          <AdminLink />
        </Suspense>
      </nav>

      <div className="mt-4 min-h-0 flex-1 overflow-y-auto px-3 pb-3 collapsed:invisible">
        {SLOT_PATHS.map((path) => (
          <div key={path} id={slotId(path)} hidden={pathname !== path} />
        ))}
        {!SLOT_PATHS.some((path) => path === pathname) && (
          <Suspense>
            <Recent onPick={rerun} />
          </Suspense>
        )}
      </div>

      {pathname !== "/" && (
        <div className="px-3 pb-2 collapsed:hidden">
          <Suspense fallback={<p className="px-3 text-sm text-muted">Conectando…</p>}>
            <DatabaseSelect />
          </Suspense>
        </div>
      )}
      <div className="flex min-h-16 items-center justify-end border-t border-line px-3 collapsed:justify-center">
        <Suspense>
          <AccessMode />
        </Suspense>
        <button
          type="button"
          aria-label="Cambiar entre tema claro y oscuro"
          title="Cambiar entre tema claro y oscuro"
          onClick={toggleTheme}
          className="icon-button"
        >
          <Sun {...ICON} className="hidden shrink-0 dark:block" />
          <Moon {...ICON} className="shrink-0 dark:hidden" />
        </button>
      </div>

      {searching && (
        <Suspense>
          <SearchDialog onPick={rerun} onClose={() => setSearching(false)} />
        </Suspense>
      )}
    </aside>
  );
}
