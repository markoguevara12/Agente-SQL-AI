import type { MetadataRoute } from "next";
import { noIndex } from "@/lib/private";

export default function robots(): MetadataRoute.Robots {
  return { rules: { userAgent: "*", ...(noIndex() ? { disallow: "/" } : { allow: "/" }) } };
}
