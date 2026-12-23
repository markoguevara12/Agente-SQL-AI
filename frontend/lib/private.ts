/**
 * Versión privada: el backend solo atiende pedidos que traen este secreto compartido. Sale del
 * servidor de Next, nunca del navegador. Sin la variable (la demo y la versión local), no se manda.
 */
export function privateHeaders(
  secret = process.env.PRIVATE_PROXY_SECRET,
): Record<string, string> {
  return secret ? { "X-Private-Proxy": secret } : {};
}

/** La versión privada no se indexa: robots.txt y X-Robots-Tag, solo con NOINDEX=true. */
export const noIndex = (value = process.env.NOINDEX) => value === "true";
