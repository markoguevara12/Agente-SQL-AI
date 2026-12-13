import { forwardPost } from "@/lib/backend";

export async function POST(
  request: Request,
  { params }: { params: Promise<{ name: string }> },
) {
  const { name } = await params;
  return forwardPost(`/tables/${encodeURIComponent(name)}/explain`, request);
}
