import { forward } from "@/lib/backend";

export function POST(request: Request) {
  return forward("/admin/proposals", request);
}
