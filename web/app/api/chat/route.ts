import type { NextRequest } from "next/server";
import { z } from "zod";
import { auth } from "@/auth";
import { rateLimit } from "@/lib/rate-limit";
import { getClientIp } from "@/lib/request";
import {
  addAssistantMessage,
  addUserMessage,
  createConversation,
  getOwnedConversation,
} from "@/lib/conversations";
import type { Source } from "@/lib/types";

export const runtime = "nodejs";

const MAX_QUERY_CHARS = 1000; // keep in sync with settings.max_query_chars

const bodySchema = z.object({
  query: z.string().trim().min(1).max(MAX_QUERY_CHARS),
  rewrite: z.boolean().optional().default(false),
  conversationId: z.string().max(64).optional(),
});

function sse(event: string, data: unknown) {
  return `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;
}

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

  // Rate limit: authenticated users by id (higher), anonymous by IP (stricter).
  const ip = await getClientIp();
  const key = userId ? `chat:u:${userId}` : `chat:ip:${ip}`;
  if (!rateLimit(key, userId ? 30 : 10, 60 * 60_000).ok) {
    return new Response(JSON.stringify({ error: "Rate limit exceeded. Try again later." }), {
      status: 429,
      headers: { "Content-Type": "application/json" },
    });
  }

  const parsed = bodySchema.safeParse(await req.json().catch(() => null));
  if (!parsed.success) return new Response("Bad request", { status: 400 });
  const { query, rewrite, conversationId } = parsed.data;

  // Authorize an existing conversation up front (404 before doing any work),
  // but defer *creating* one until the RAG service answers — otherwise an
  // outage litters the history with empty conversations.
  let convId: string | null = null;
  if (userId && conversationId) {
    const owned = await getOwnedConversation(userId, conversationId);
    if (!owned) return new Response("Not found", { status: 404 });
    convId = owned.id;
  }

  // Forward client cancellation upstream so aborting the stream also stops the
  // LLM generation instead of leaving it running to completion.
  const controller = new AbortController();
  const onAbort = () => controller.abort();
  req.signal.addEventListener("abort", onAbort, { once: true });

  // Call the internal RAG service with the shared secret.
  let upstream: Response;
  try {
    upstream = await fetch(`${process.env.RAG_API_URL}/chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "x-api-key": process.env.API_SHARED_SECRET ?? "",
      },
      body: JSON.stringify({ query, rewrite }),
      signal: controller.signal,
    });
  } catch (error) {
    console.error("RAG service unreachable:", error);
    req.signal.removeEventListener("abort", onAbort);
    return new Response(sse("error", { message: "The assistant is unavailable right now." }), {
      headers: { "Content-Type": "text/event-stream" },
    });
  }
  if (!upstream.ok || !upstream.body) {
    console.error(`RAG service returned ${upstream.status}`);
    req.signal.removeEventListener("abort", onAbort);
    return new Response(sse("error", { message: "The assistant is unavailable right now." }), {
      headers: { "Content-Type": "text/event-stream" },
    });
  }

  // Upstream is confirmed reachable — now it is safe to persist.
  if (userId) {
    if (!convId) convId = (await createConversation(userId, query)).id;
    await addUserMessage(convId, query);
  }

  const encoder = new TextEncoder();
  const decoder = new TextDecoder();
  const upstreamReader = upstream.body.getReader();

  // Accumulate the answer as we forward it, then persist once on completion.
  let buffer = "";
  let answerText = "";
  let refused = false;
  let confidence = 0;
  let sources: Source[] = [];
  let sawDone = false;

  const parseBlock = (block: string) => {
    const event = /event:\s*(.*)/.exec(block)?.[1]?.trim();
    // Per the SSE spec a `data:` line's value is everything after the colon with
    // at most ONE leading space removed, and multiple data lines join with "\n".
    // Trimming and concatenating corrupted any payload with meaningful
    // whitespace — including the leading spaces between streamed answer tokens.
    const dataLines = block.split("\n").filter((l) => l.startsWith("data:"));
    if (dataLines.length === 0) return;
    const data = dataLines
      .map((l) => (l.startsWith("data: ") ? l.slice(6) : l.slice(5)))
      .join("\n");
    if (!data) return;
    try {
      const d = JSON.parse(data);
      if (event === "token" && typeof d.text === "string") answerText += d.text;
      else if (event === "sources") {
        refused = Boolean(d.refused);
        confidence = Number(d.confidence ?? 0);
        sources = (d.sources as Source[]) ?? [];
      } else if (event === "done") {
        sawDone = true;
      }
    } catch (error) {
      console.error("Malformed SSE block from RAG service:", error);
    }
  };

  const stream = new ReadableStream({
    async start(controllerOut) {
      if (convId) controllerOut.enqueue(encoder.encode(sse("meta", { conversationId: convId })));
      let complete = false;
      try {
        for (;;) {
          const { done, value } = await upstreamReader.read();
          if (done) break;
          const chunk = decoder.decode(value, { stream: true });
          controllerOut.enqueue(encoder.encode(chunk)); // forward raw SSE unchanged
          buffer += chunk;
          let idx: number;
          while ((idx = buffer.indexOf("\n\n")) !== -1) {
            parseBlock(buffer.slice(0, idx));
            buffer = buffer.slice(idx + 2);
          }
        }
        // Only a stream that reached the upstream `done` event carries a whole
        // answer. Anything else is a truncated generation.
        complete = sawDone;
      } catch (error) {
        console.error("Chat stream interrupted:", error);
        controllerOut.enqueue(
          encoder.encode(sse("error", { message: "The connection was interrupted." })),
        );
      } finally {
        req.signal.removeEventListener("abort", onAbort);
        if (convId && answerText) {
          if (complete) {
            try {
              await addAssistantMessage(convId, { content: answerText, refused, confidence, sources });
            } catch (error) {
              console.error("Failed to persist assistant message:", error);
            }
          } else {
            // Storing a half-finished answer as if it were complete means the
            // user re-opens the conversation later and sees a truncated answer
            // with no indication it was cut off.
            console.warn(
              `Partial answer for conversation ${convId} — not persisting (${answerText.length} chars)`,
            );
          }
        }
        controllerOut.close();
      }
    },
    cancel() {
      // The client went away: stop reading and abort the upstream request.
      controller.abort();
      upstreamReader.cancel().catch((error) => {
        console.error("Failed to cancel upstream reader:", error);
      });
    },
  });

  return new Response(stream, {
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache",
    },
  });
}
