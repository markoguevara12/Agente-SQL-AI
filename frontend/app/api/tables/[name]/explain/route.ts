import { forward } from "@/lib/backend";

export async function POST(
  request: Request,
  { params }: { params: Promise<{ name: string }> },
) {
  const { name } = await params;
  return forward(`/tables/${encodeURIComponent(name)}/explain`, request);
}
