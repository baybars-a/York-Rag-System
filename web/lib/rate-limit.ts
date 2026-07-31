// In-memory fixed-window rate limiter. Fine for a single instance / dev.
// PRODUCTION: replace the Map with Redis/Upstash so limits hold across instances.

type Bucket = { count: number; reset: number };
const store = new Map<string, Bucket>();

export interface RateResult {
  ok: boolean;
  retryAfter: number; // seconds until the window resets
}

export function rateLimit(key: string, limit: number, windowMs: number): RateResult {
  const now = Date.now();
  const bucket = store.get(key);

  if (!bucket || now > bucket.reset) {
    store.set(key, { count: 1, reset: now + windowMs });
    // Opportunistic cleanup so the map can't grow unbounded.
    if (store.size > 10_000) {
      for (const [k, b] of store) if (now > b.reset) store.delete(k);
    }
    return { ok: true, retryAfter: 0 };
  }

  if (bucket.count >= limit) {
    return { ok: false, retryAfter: Math.ceil((bucket.reset - now) / 1000) };
  }

  bucket.count += 1;
  return { ok: true, retryAfter: 0 };
}
