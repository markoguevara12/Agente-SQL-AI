// Solo para código de servidor: el navegador no conoce la dirección del backend.
export const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

export async function readBackend<T>(path: string): Promise<T | null> {
  try {
    const response = await fetch(`${API_URL}${path}`, { signal: AbortSignal.timeout(10_000) });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}

export async function forwardPost(path: string, request: Request) {
  try {
    const response = await fetch(`${API_URL}${path}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Admin-Key": request.headers.get("X-Admin-Key") ?? "",
      },
      body: await request.text(),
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
      { detail: "No hay conexión con el backend." },
      { status: 502 },
    );
  }
}
