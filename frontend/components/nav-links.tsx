"use client";

import { MessageSquare, Network, ShieldCheck, SlidersHorizontal } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/", label: "Preguntar", Icon: MessageSquare },
  { href: "/explorar", label: "Explorar la base", Icon: Network },
  { href: "/reglas", label: "Reglas", Icon: SlidersHorizontal },
];

const ADMIN_PATH = "/administrar";
const ADMIN_LINK = { href: ADMIN_PATH, label: "Administrar", Icon: ShieldCheck };

/** El panel trabaja con otro usuario de la base, que sí puede modificarla. */
export function AccessMode() {
  return usePathname() === ADMIN_PATH ? "con permisos de cambio" : "solo lectura";
}

export function NavLinks({ admin }: { admin: boolean }) {
  const pathname = usePathname();
  return (
    <nav className="-mx-2 flex flex-wrap gap-1 text-sm">
      {[...LINKS, ...(admin ? [ADMIN_LINK] : [])].map(({ href, label, Icon }) => (
        <Link
          key={href}
          href={href}
          aria-current={pathname === href ? "page" : undefined}
          className="flex items-center gap-2 whitespace-nowrap rounded-[10px] px-2.5 py-1.5 text-muted transition-colors duration-150 hover:bg-hover hover:text-foreground aria-[current=page]:bg-panel aria-[current=page]:text-foreground"
        >
          <Icon aria-hidden size={16} strokeWidth={1.75} />
          {label}
        </Link>
      ))}
    </nav>
  );
}
