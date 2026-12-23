import { cookies } from "next/headers";
import { DATABASE_COOKIE } from "./database-cookie";
import { privateHeaders } from "./private";
import { visitorHeaders } from "./visitor";
import type { Database } from "./types";

// Solo para código de servidor: el navegador no conoce la dirección del backend.
export const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

/** Agrega la base elegida. Sin elección, el backend usa la primera de sus perfiles. */
async function withDatabase(path: string) {
  const chosen = (await cookies()).get(DATABASE_COOKIE)?.value;
  return chosen ? `${path}?base=${encodeURIComponent(chosen)}` : path;
}

/** Las bases disponibles y la elegida, o null si lo elegido ya no existe. */
export async function readDatabases() {
  const databases = (await readBackend<Database[]>("/databases")) ?? [];
  const chosen = (await cookies()).get(DATABASE_COOKIE)?.value;
  const current = chosen ? databases.find((d) => d.name === chosen) : databases[0];
  return { databases, current: current ?? null };
}

export async function readBackend<T>(path: string, timeout = 10_000): Promise<T | null> {
  const url = `${API_URL}${await withDatabase(path)}`;
  try {
    const response = await fetch(url, {
      headers: privateHeaders(),
      signal: AbortSignal.timeout(timeout),
    });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}

/** Reenvía el pedido al backend con el mismo método. Con ?base=, usa esa y no la del menú. */
export async function forward(path: string, request: Request) {
  const base = new URL(request.url).searchParams.get("base");
  const target = base ? `${path}?base=${encodeURIComponent(base)}` : await withDatabase(path);
  const url = `${API_URL}${target}`;
  try {
    const response = await fetch(url, {
      method: request.method,
      headers: {
        "Content-Type": "application/json",
        "X-Admin-Key": request.headers.get("X-Admin-Key") ?? "",
        ...visitorHeaders(request),
        ...privateHeaders(),
      },
      body: (await request.text()) || undefined,
      signal: AbortSignal.timeout(240_000),
    });
    if (response.status === 204) return new Response(null, { status: 204 });
    return new Response(await response.text(), {
      status: response.status,
      headers: { "Content-Type": "application/json" },
    });
  } catch (error) {
    console.error(`No se pudo llamar a ${path}:`, error);
    return Response.json(
      { detail: "No hay conexión con el servidor." },
      { status: 502 },
    );
  }
}
