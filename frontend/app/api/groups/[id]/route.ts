import { forward } from "@/lib/backend";

type Context = { params: Promise<{ id: string }> };

async function forwardGroup(request: Request, { params }: Context) {
  const { id } = await params;
  return forward(`/groups/${encodeURIComponent(id)}`, request);
}

export { forwardGroup as DELETE, forwardGroup as PUT };
