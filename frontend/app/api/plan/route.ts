import { forwardPost } from "@/lib/backend";

export function POST(request: Request) {
  return forwardPost("/plan", request);
}
