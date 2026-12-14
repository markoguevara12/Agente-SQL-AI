import { forward } from "@/lib/backend";

export const GET = (request: Request) => forward("/schema", request);
