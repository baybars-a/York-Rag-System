import type { NextRequest } from "next/server";
import { configuredOrigin } from "./lib/origin";

export function proxy(req: NextRequest) {
  const url = configuredOrigin();
  if (!url && process.env.NODE_ENV !== "production") return;
  if (
    !url ||
    req.headers.get("host")?.toLowerCase() !== url.host ||
    (req.headers.has("x-forwarded-host") &&
      req.headers.get("x-forwarded-host") !== url.host)
  ) {
    return new Response("Set AUTH_URL to the exact public origin.", {
      status: 421,
    });
  }
  const origin = req.headers.get("origin");
  if (origin && req.method !== "GET" && origin !== url.origin) {
    return new Response("Origin mismatch", { status: 403 });
  }
}
