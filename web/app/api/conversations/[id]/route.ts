import type { NextRequest } from "next/server";
import { auth } from "@/auth";
import {
  getConversationWithMessages,
  deleteConversation,
  MAX_MESSAGES_PAGE,
} from "@/lib/conversations";
import { rateLimit } from "@/lib/rate-limit";

export const runtime = "nodejs";

type Ctx = { params: Promise<{ id: string }> };

export async function GET(req: NextRequest, ctx: Ctx) {
  const session = await auth();
  const userId = session?.user?.id;
  if (!userId) return new Response("Unauthorized", { status: 401 });

  // Authenticated does not mean unmetered.
  if (!rateLimit(`conversation:${userId}`, 120, 60_000).ok) {
    return new Response("Rate limit exceeded", { status: 429 });
  }

  const { id } = await ctx.params;
  const limitParam = Number.parseInt(req.nextUrl.searchParams.get("limit") ?? "", 10);
  const limit = Number.isFinite(limitParam) ? limitParam : MAX_MESSAGES_PAGE;

  const conv = await getConversationWithMessages(userId, id, {
    limit,
    cursor: req.nextUrl.searchParams.get("cursor") ?? undefined,
  });
  if (!conv) return new Response("Not found", { status: 404 });
  return Response.json(conv);
}

export async function DELETE(_req: NextRequest, ctx: Ctx) {
  const session = await auth();
  const userId = session?.user?.id;
  if (!userId) return new Response("Unauthorized", { status: 401 });

  if (!rateLimit(`conversation-delete:${userId}`, 60, 60_000).ok) {
    return new Response("Rate limit exceeded", { status: 429 });
  }

  const { id } = await ctx.params;
  await deleteConversation(userId, id);
  return new Response(null, { status: 204 });
}
