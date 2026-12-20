import { forward } from "@/lib/backend";

export function GET(request: Request) {
  return forward("/admin/databases", request);
}
