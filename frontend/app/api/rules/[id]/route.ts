import { forward } from "@/lib/backend";

export async function DELETE(request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return forward(`/rules/${encodeURIComponent(id)}`, request);
}
