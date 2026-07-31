import type { Source, Stage } from "./types";

// The browser talks only to same-origin Next.js routes. Next.js proxies to the
// internal RAG service — the FastAPI engine is never exposed to the client.

export interface ChatCallbacks {
  onMeta?: (conversationId: string) => void;
  onStatus: (stage: Stage) => void;
  onSources: (refused: boolean, confidence: number, sources: Source[]) => void;
  onToken: (text: string) => void;
  onDone: (refused: boolean) => void;
  onError: (message: string) => void;
}

export async function streamChat(
  query: string,
  rewrite: boolean,
  conversationId: string | null,
  cb: ChatCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  let res: Response;
  try {
    res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, rewrite, conversationId: conversationId ?? undefined }),
      signal,
    });
  } catch (error) {
    if ((error as Error)?.name === "AbortError") return; // user cancelled
    console.error("Chat request failed:", error);
    cb.onError("Can't reach the server.");
    return;
  }
  if (res.status === 429) {
    cb.onError("You're sending questions too quickly. Please wait a moment.");
    return;
  }
  if (!res.ok || !res.body) {
    cb.onError(`Server responded ${res.status}.`);
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const dispatch = (block: string) => {
    let event = "message";
    const dataLines: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) event = line.slice(6).trim();
      // Per the SSE spec: strip exactly one leading space after the colon, and
      // join multiple data lines with "\n". Trimming each line and concatenating
      // destroys meaningful whitespace in the payload.
      else if (line.startsWith("data:")) {
        dataLines.push(line.startsWith("data: ") ? line.slice(6) : line.slice(5));
      }
    }
    const data = dataLines.join("\n");
    if (!data) return;
    let payload: Record<string, unknown>;
    try {
      payload = JSON.parse(data);
    } catch (error) {
      console.error("Malformed SSE payload:", error);
      return;
    }
    switch (event) {
      case "meta":
        cb.onMeta?.(String(payload.conversationId ?? ""));
        break;
      case "status":
        cb.onStatus(payload.stage as Stage);
        break;
      case "sources":
        cb.onSources(
          Boolean(payload.refused),
          Number(payload.confidence ?? 0),
          (payload.sources as Source[]) ?? [],
        );
        break;
      case "token":
        cb.onToken(String(payload.text ?? ""));
        break;
      case "error":
        cb.onError(String(payload.message ?? "Generation failed."));
        break;
      case "done":
        cb.onDone(Boolean(payload.refused));
        break;
    }
  };

  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let idx: number;
      while ((idx = buffer.indexOf("\n\n")) !== -1) {
        const block = buffer.slice(0, idx);
        buffer = buffer.slice(idx + 2);
        if (block.trim()) dispatch(block);
      }
    }
  } catch (error) {
    if (!signal?.aborted) {
      console.error("Chat stream interrupted:", error);
      cb.onError("The connection was interrupted.");
    }
  }
}

// ── History (authenticated) ──────────────────────────────────────────────────
export interface ConversationSummary {
  id: string;
  title: string | null;
  updatedAt: string;
}

interface StoredMessage {
  role: "user" | "assistant";
  content: string;
  refused: boolean;
  confidence: number | null;
  sourcesJson: string | null;
}

/** The list endpoint is cursor-paginated; `nextCursor` is null on the last page. */
export async function listConversations(
  cursor?: string,
): Promise<{ items: ConversationSummary[]; nextCursor: string | null }> {
  const qs = cursor ? `?cursor=${encodeURIComponent(cursor)}` : "";
  const res = await fetch(`/api/conversations${qs}`);
  if (!res.ok) return { items: [], nextCursor: null };
  const data = await res.json();
  return { items: data.items ?? [], nextCursor: data.nextCursor ?? null };
}

export async function loadConversationMessages(id: string): Promise<StoredMessage[]> {
  const res = await fetch(`/api/conversations/${id}`);
  if (!res.ok) return [];
  const data = await res.json();
  return (data.messages ?? []) as StoredMessage[];
}

export async function deleteConversation(id: string): Promise<void> {
  const res = await fetch(`/api/conversations/${id}`, { method: "DELETE" });
  if (!res.ok) console.error(`Failed to delete conversation ${id}: ${res.status}`);
}

export { type StoredMessage };
