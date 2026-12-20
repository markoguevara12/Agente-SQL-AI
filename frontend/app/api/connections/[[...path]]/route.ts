import { forward } from "@/lib/backend";

type Context = { params: Promise<{ path?: string[] }> };

async function forwardConnection(request: Request, { params }: Context) {
  // Sin clave, otra página abierta en el navegador podría enviar el pedido. El backend lo revisa
  // también, pero a él no le llega el origen.
  const origin = request.headers.get("origin");
  if (origin && URL.parse(origin)?.host !== request.headers.get("host")) {
    return Response.json({ detail: "Ese pedido viene de otro sitio." }, { status: 403 });
  }
  const { path = [] } = await params;
  return forward(["/connections", ...path.map(encodeURIComponent)].join("/"), request);
}

export { forwardConnection as GET, forwardConnection as POST, forwardConnection as PUT };
