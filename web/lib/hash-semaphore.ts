/**
 * Concurrency cap for Argon2 hashing.
 *
 * Each hash allocates ~19 MiB (memoryCost 19456 KiB) and occupies a libuv
 * threadpool slot. Without a cap, concurrent sign-up requests multiply that
 * allocation and exhaust memory / starve every other async filesystem and crypto
 * operation in the process. The rate limiter is the first line of defence; this
 * is the backstop for whatever gets through it.
 */
const MAX_CONCURRENT_HASHES = Number.parseInt(
  process.env.MAX_CONCURRENT_HASHES ?? "4", // matches the default libuv threadpool
  10,
);

let active = 0;
const waiting: Array<() => void> = [];

export async function withHashLimit<T>(fn: () => Promise<T>): Promise<T> {
  if (active >= MAX_CONCURRENT_HASHES) {
    await new Promise<void>((resolve) => waiting.push(resolve));
  }
  active += 1;
  try {
    return await fn();
  } finally {
    active -= 1;
    waiting.shift()?.();
  }
}
