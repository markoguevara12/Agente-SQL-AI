import { forward } from "@/lib/backend";

type Context = { params: Promise<{ path?: string[] }> };

async function forwardConnection(request: Request, { params }: Context) {
  const { path = [] } = await params;
  return forward(["/admin/connections", ...path.map(encodeURIComponent)].join("/"), request);
}

export { forwardConnection as GET, forwardConnection as POST, forwardConnection as PUT };
