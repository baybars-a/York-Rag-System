import type { NextConfig } from "next";
import path from "node:path";

// Applied to every response. `frame-ancestors 'none'` plus X-Frame-Options is
// belt-and-braces clickjacking protection: without it, the chat UI (which acts
// with the signed-in user's session) can be framed and click-hijacked.
const securityHeaders = [
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  {
    key: "Permissions-Policy",
    value: "camera=(), microphone=(), geolocation=(), interest-cohort=()",
  },
  {
    key: "Content-Security-Policy",
    value: [
      "default-src 'self'",
      // 'unsafe-inline'/'unsafe-eval' are required by Next's dev overlay and
      // inline bootstrap script. Tighten to a nonce-based policy once the
      // inline scripts are audited.
      "script-src 'self' 'unsafe-inline' 'unsafe-eval'",
      "style-src 'self' 'unsafe-inline'",
      "img-src 'self' data:",
      "font-src 'self' data:",
      "connect-src 'self'",
      "frame-ancestors 'none'",
      "base-uri 'self'",
      "form-action 'self'",
      "object-src 'none'",
    ].join("; "),
  },
  {
    key: "Strict-Transport-Security",
    value: "max-age=31536000; includeSubDomains",
  },
];

const nextConfig: NextConfig = {
  // Pin the workspace root to this app so Next doesn't pick up a parent lockfile.
  turbopack: { root: path.resolve(__dirname) },
  // Keep native modules out of the bundle — they load from node_modules at runtime.
  serverExternalPackages: [
    "@prisma/adapter-better-sqlite3",
    "better-sqlite3",
    "@node-rs/argon2",
  ],
  async headers() {
    return [{ source: "/(.*)", headers: securityHeaders }];
  },
};

export default nextConfig;
