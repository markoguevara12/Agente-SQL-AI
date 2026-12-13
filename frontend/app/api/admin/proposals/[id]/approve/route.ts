import { forward } from "@/lib/backend";

export async function POST(
  request: Request,
  { params }: { params: Promise<{ id: string }> },
) {
  const { id } = await params;
  return forward(`/admin/proposals/${encodeURIComponent(id)}/approve`, request);
}
