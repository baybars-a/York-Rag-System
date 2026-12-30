import type { NextRequest } from "next/server";
import { z } from "zod";
import { auth } from "@/auth";
import { rateLimit } from "@/lib/rate-limit";
import { getClientIp } from "@/lib/request";
import { storeTurn, getOwnedConversation } from "@/lib/conversations";
import { frame, readTurn } from "@/lib/outcome";
export const runtime = "nodejs";

const MAX_QUERY_CHARS = 1000; // keep in sync with settings.max_query_chars

const bodySchema = z.object({
  query: z.string().trim().min(1).max(MAX_QUERY_CHARS),
  rewrite: z.boolean().optional().default(false),
  owner: z.string().min(1).max(128).optional(),
  conversationId: z.string().max(64).optional(),
});

export async function POST(req: NextRequest) {
  // CSRF defense-in-depth: reject cross-site POSTs (SameSite=Lax already blocks
  // the cookie; this rejects the request outright too).
  const origin = req.headers.get("origin");
  const host = req.headers.get("host");
  if (origin && host && new URL(origin).host !== host) {
    return new Response("Forbidden", { status: 403 });
  }

  const session = await auth();
  const userId = session?.user?.id ?? null;

  // Never silently downgrade an expired saved turn to an anonymous question.
  if (session && !userId)
    return new Response("Session expired", { status: 401 });

  // Rate limit: authenticated users by id (higher), anonymous by IP (stricter).
  const ip = await getClientIp();
  const key = userId ? `chat:u:${userId}` : `chat:ip:${ip}`;
  if (!rateLimit(key, userId ? 30 : 10, 60 * 60_000).ok) {
    return new Response(
      JSON.stringify({ error: "Rate limit exceeded. Try again later." }),
      {
        status: 429,
        headers: { "Content-Type": "application/json" },
      },
    );
  }

  const parsed = bodySchema.safeParse(await req.json().catch(() => null));
  if (!parsed.success) return new Response("Bad request", { status: 400 });
  const { query, rewrite, conversationId, owner } = parsed.data;
  if (owner && userId !== owner)
    return new Response("Session expired", { status: 401 });

  // Authorize an existing conversation up front (404 before doing any work),
  // but defer *creating* one until the RAG service answers — otherwise an
  // outage litters the history with empty conversations.
  if (!userId && conversationId)
    return new Response("Session expired", { status: 401 });
  let convId: string | null = null;
  if (userId && conversationId) {
    const owned = await getOwnedConversation(userId, conversationId);
    if (!owned) return new Response("Not found", { status: 404 });
    convId = owned.id;
  }

  const cancel = new AbortController();
  const signal = AbortSignal.any([
    req.signal,
    cancel.signal,
    AbortSignal.timeout(220000),
  ]);
  let upstream: Response;
  try {
    upstream = await fetch(process.env.RAG_API_URL + "/chat", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "x-api-key": process.env.API_SHARED_SECRET ?? "",
      },
      body: JSON.stringify({ query, rewrite }),
      signal,
    });
  } catch {
    return new Response("Unavailable", { status: 503 });
  }
  const body = upstream.body;
  if (!upstream.ok || !body) {
    await body?.cancel();
    return new Response("Unavailable", { status: 503 });
  }
  const bytes = new TextEncoder();
  const stream = new ReadableStream({
    async start(controller) {
      const emit = (event: string, data: unknown) => {
        if (!cancel.signal.aborted)
          controller.enqueue(bytes.encode(frame(event, data)));
      };
      let reason = "unavailable";
      try {
        const result = await readTurn(body, (stage) =>
          emit("status", { stage }),
        );
        signal.throwIfAborted();
        if (userId) {
          reason = "persistence";
          if ((await auth())?.user?.id !== userId)
            throw Error("Session expired");
          const conversationId = await storeTurn(userId, convId, query, result);
          emit("meta", { conversationId });
        }
        emit("sources", {
          sources: result.sources,
          refused: result.refused,
          confidence: result.confidence,
        });
        emit("token", { text: result.answer });
        emit("done", result);
      } catch {
        emit("error", { status: "error", reason, sources: [] });
      } finally {
        if (!cancel.signal.aborted) controller.close();
        cancel.abort();
      }
    },
    cancel() {
      cancel.abort();
    },
  });
  return new Response(stream, {
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-store",
    },
  });
}
