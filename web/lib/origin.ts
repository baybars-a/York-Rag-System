export function configuredOrigin(value = process.env.AUTH_URL) {
  if (!value) return null;
  try {
    const url = new URL(value);
    const local = ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
    if (
      url.username ||
      url.password ||
      url.pathname !== "/" ||
      url.search ||
      url.hash
    )
      return null;
    if (url.protocol !== "https:" && !(local && url.protocol === "http:"))
      return null;
    return url;
  } catch {
    return null;
  }
}
