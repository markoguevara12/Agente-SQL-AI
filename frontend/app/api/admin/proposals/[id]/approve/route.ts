import { forwardPost } from "@/lib/backend";

export async function POST(
  request: Request,
  { params }: { params: Promise<{ id: string }> },
) {
  const { id } = await params;
  return forwardPost(`/admin/proposals/${encodeURIComponent(id)}/approve`, request);
}
