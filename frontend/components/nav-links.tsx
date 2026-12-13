"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/", label: "Preguntar" },
  { href: "/explorar", label: "Explorar la base" },
  { href: "/reglas", label: "Reglas" },
];

const ADMIN_PATH = "/administrar";

/** El panel trabaja con otro usuario de la base, que sí puede modificarla. */
export function AccessMode() {
  return usePathname() === ADMIN_PATH ? "con permisos de cambio" : "solo lectura";
}

export function NavLinks({ admin }: { admin: boolean }) {
  const pathname = usePathname();
  return (
    <nav className="flex gap-4 text-sm">
      {[...LINKS, ...(admin ? [{ href: ADMIN_PATH, label: "Administrar" }] : [])].map(({ href, label }) => (
        <Link
          key={href}
          href={href}
          aria-current={pathname === href ? "page" : undefined}
          className="text-muted hover:text-foreground aria-[current=page]:text-foreground aria-[current=page]:underline aria-[current=page]:underline-offset-4"
        >
          {label}
        </Link>
      ))}
    </nav>
  );
}
