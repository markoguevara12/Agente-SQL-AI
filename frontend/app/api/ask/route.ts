import { API_URL } from "@/lib/api";

// El navegador habla solo con Next.js; la dirección del backend no se expone.
export async function POST(request: Request) {
  try {
    const response = await fetch(`${API_URL}/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: await request.text(),
      signal: AbortSignal.timeout(240_000),
    });
    return new Response(await response.text(), {
      status: response.status,
      headers: { "Content-Type": "application/json" },
    });
  } catch (error) {
    console.error("No se pudo llamar a la API:", error);
    return Response.json(
      { detail: "No hay conexión con el backend." },
      { status: 502 },
    );
  }
}
