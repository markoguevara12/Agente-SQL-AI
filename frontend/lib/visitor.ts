/**
 * La IP del visitante, para el tope de uso de la IA en la demo. El backend ve la de este
 * servidor: le cree a la que mandamos solo si llega con el secreto compartido.
 */
export function visitorHeaders(
  request: Request,
  secret = process.env.DEMO_PROXY_SECRET,
): Record<string, string> {
  // Vercel pone estos encabezados y pisa los que mande el navegador
  const ip =
    request.headers.get("x-real-ip") ??
    request.headers.get("x-forwarded-for")?.split(",")[0]?.trim();
  return secret && ip ? { "X-Client-IP": ip, "X-Demo-Proxy": secret } : {};
}
