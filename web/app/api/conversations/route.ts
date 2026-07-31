import type { NextRequest } from "next/server";
import { auth } from "@/auth";
import { listConversations, MAX_CONVERSATIONS_PAGE } from "@/lib/conversations";
import { rateLimit } from "@/lib/rate-limit";

export const runtime = "nodejs";

const DEFAULT_LIMIT = 30;

export async function GET(req: NextRequest) {
  const session = await auth();
  const userId = session?.user?.id;
  if (!userId) return new Response("Unauthorized", { status: 401 });

  // Authenticated does not mean unmetered.
  if (!rateLimit(`conversations:${userId}`, 120, 60_000).ok) {
    return new Response("Rate limit exceeded", { status: 429 });
  }

  const { searchParams } = new URL(req.url);
  const limitParam = Number.parseInt(searchParams.get("limit") ?? "", 10);
  const limit = Number.isFinite(limitParam) ? limitParam : DEFAULT_LIMIT;
  const cursor = searchParams.get("cursor") ?? undefined;

  const effectiveLimit = Math.min(Math.max(limit, 1), MAX_CONVERSATIONS_PAGE);
  const items = await listConversations(userId, { limit: effectiveLimit, cursor });
  // A full page means there may be more; anything short is the end.
  const nextCursor =
    items.length === effectiveLimit ? items[items.length - 1].id : null;

  return Response.json({ items, nextCursor });
}
