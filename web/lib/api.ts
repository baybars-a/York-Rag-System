import { readTurn, type Stage } from "./outcome";

export async function streamChat(
  query: string,
  rewrite: boolean,
  conversationId: string | null,
  stage: (value: Stage) => void,
  meta: (id: string) => void,
  signal: AbortSignal,
  owner?: string,
) {
  const res = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      query,
      rewrite,
      owner,
      conversationId: conversationId ?? undefined,
    }),
    signal: AbortSignal.any([signal, AbortSignal.timeout(230000)]),
  });
  if (res.status === 429)
    throw Error("Please wait before sending another question.");
  if (res.status === 401) throw Error("Session expired. Sign in again.");
  if (!res.ok || !res.body) throw Error("Unavailable");
  return readTurn(res.body, stage, meta);
}

// ── History (authenticated) ──────────────────────────────────────────────────
export interface ConversationSummary {
  id: string;
  title: string | null;
  updatedAt: string;
}

interface StoredMessage {
  id: string;
  outcomeJson?: string;
  turnId?: string;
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
  if (!res.ok) throw Error("History unavailable");
  const data = await res.json();
  return { items: data.items ?? [], nextCursor: data.nextCursor ?? null };
}

export async function loadConversationMessages(
  id: string,
  signal: AbortSignal,
): Promise<StoredMessage[]> {
  const pages: StoredMessage[][] = [];
  const seen = new Set<string>();
  let cursor: string | null = null;
  do {
    const url: string =
      "/api/conversations/" +
      encodeURIComponent(id) +
      (cursor ? "?cursor=" + encodeURIComponent(cursor) : "");
    const res = await fetch(url, { signal });
    if (!res.ok) throw Error("History unavailable");
    const data = await res.json();
    pages.push(data.messages);
    cursor = data.nextCursor;
    if (cursor && seen.has(cursor)) throw Error("Invalid cursor");
    if (cursor) seen.add(cursor);
  } while (cursor);
  return pages.reverse().flat();
}

export async function deleteConversation(id: string) {
  const res = await fetch("/api/conversations/" + encodeURIComponent(id), {
    method: "DELETE",
  });
  if (!res.ok) throw Error("Deletion failed");
}

export type { StoredMessage };
