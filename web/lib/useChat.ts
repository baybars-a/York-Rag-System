"use client";

import { useCallback, useRef, useState } from "react";
import { loadConversationMessages, streamChat, type StoredMessage } from "./api";
import type { Source, Turn } from "./types";

const emptyAnswer = () => ({ text: "", refused: false, confidence: 0, sources: [] });

function messagesToTurns(messages: StoredMessage[]): Turn[] {
  const turns: Turn[] = [];
  for (const m of messages) {
    if (m.role === "user") {
      turns.push({
        id: crypto.randomUUID(),
        query: m.content,
        answer: emptyAnswer(),
        stage: null,
        streaming: false,
      });
    } else {
      const last = turns[turns.length - 1];
      if (!last) continue;
      let sources: Source[] = [];
      try {
        sources = m.sourcesJson ? (JSON.parse(m.sourcesJson) as Source[]) : [];
      } catch (error) {
        console.error("Stored sources JSON is malformed:", error);
      }
      last.answer = {
        text: m.content,
        refused: m.refused,
        confidence: m.confidence ?? 0,
        sources,
      };
    }
  }
  return turns;
}

export function useChat() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const patch = useCallback((id: string, fn: (t: Turn) => Turn) => {
    setTurns((prev) => prev.map((t) => (t.id === id ? fn(t) : t)));
  }, []);

  const send = useCallback(
    (query: string, rewrite = false) => {
      const q = query.trim();
      if (!q || busy) return;
      const id = crypto.randomUUID();
      setTurns((prev) => [
        ...prev,
        { id, query: q, answer: emptyAnswer(), stage: "searching", streaming: true },
      ]);
      setBusy(true);
      const ctrl = new AbortController();
      abortRef.current = ctrl;

      streamChat(
        q,
        rewrite,
        conversationId,
        {
          onMeta: (cid) => cid && setConversationId(cid),
          onStatus: (stage) => patch(id, (t) => ({ ...t, stage })),
          onSources: (refused, confidence, sources) =>
            patch(id, (t) => ({ ...t, answer: { ...t.answer, refused, confidence, sources } })),
          onToken: (text) =>
            patch(id, (t) => ({ ...t, answer: { ...t.answer, text: t.answer.text + text } })),
          onError: (message) =>
            patch(id, (t) => ({ ...t, error: message, stage: null, streaming: false })),
          onDone: (refused) =>
            patch(id, (t) => ({
              ...t,
              stage: null,
              streaming: false,
              answer: { ...t.answer, refused },
            })),
        },
        ctrl.signal,
      ).finally(() => {
        setBusy(false);
        abortRef.current = null;
      });
    },
    [busy, conversationId, patch],
  );

  const load = useCallback(async (id: string) => {
    abortRef.current?.abort();
    const messages = await loadConversationMessages(id);
    setTurns(messagesToTurns(messages));
    setConversationId(id);
    setBusy(false);
  }, []);

  const stop = useCallback(() => {
    abortRef.current?.abort();
    setBusy(false);
  }, []);

  const reset = useCallback(() => {
    abortRef.current?.abort();
    setTurns([]);
    setConversationId(null);
    setBusy(false);
  }, []);

  return { turns, busy, conversationId, send, stop, reset, load };
}
