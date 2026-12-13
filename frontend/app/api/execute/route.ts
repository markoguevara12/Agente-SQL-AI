import { forwardPost } from "@/lib/backend";

export async function POST(request: Request) {
  return forwardPost("/execute", request);
}
