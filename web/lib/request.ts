import { headers } from "next/headers";

/**
 * Number of reverse proxies you control between the internet and this app.
 * 0 (the default) means the app is directly exposed, so `x-forwarded-for` is
 * entirely attacker-controlled and must not be trusted.
 *
 * Behind a single proxy (nginx, Vercel, Cloudflare) set TRUSTED_PROXY_DEPTH=1.
 */
const TRUSTED_PROXY_DEPTH = Number.parseInt(process.env.TRUSTED_PROXY_DEPTH ?? "0", 10);

/**
 * Client IP for rate limiting.
 *
 * Taking `x-forwarded-for[0]` defeats the rate limiter completely: a client can
 * send a different fabricated value on every request and get a fresh bucket each
 * time. Only the entries appended by proxies we control are trustworthy, and
 * those are at the *end* of the list — so we count in from the right.
 */
export async function getClientIp(): Promise<string> {
  const h = await headers();

  if (TRUSTED_PROXY_DEPTH <= 0) {
    // No trusted proxies: ignore forwarded headers entirely rather than trust a
    // value the client wrote. `x-real-ip` is set by the proxy, not the client,
    // so it is usable when present.
    return h.get("x-real-ip") ?? "unknown";
  }

  const xff = h.get("x-forwarded-for");
  if (!xff) return h.get("x-real-ip") ?? "unknown";

  const parts = xff
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  if (parts.length === 0) return h.get("x-real-ip") ?? "unknown";

  // The last TRUSTED_PROXY_DEPTH entries were appended by our own proxies; the
  // one just before them is the furthest-left address we can actually vouch for.
  const idx = Math.max(0, parts.length - TRUSTED_PROXY_DEPTH);
  return parts[idx] ?? parts[parts.length - 1] ?? "unknown";
}
