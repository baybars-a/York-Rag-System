"use client";
import { useEffect, useCallback, useRef, useState } from "react";
import {
  loadConversationMessages,
  streamChat,
  type StoredMessage,
} from "./api";
import { outcome } from "./outcome";
import type { Turn } from "./types";

function messagesToTurns(messages: StoredMessage[]) {
  const turns = new Map<string, Turn>();
  for (const msg of messages) {
    const id = msg.turnId ?? msg.id;
    if (msg.role === "user") {
      turns.set(id, {
        id,
        query: msg.content,
        answer: null,
        streaming: false,
        stage: null,
        error:
          "This earlier turn has no validated result. Ask again to check the current snapshot.",
      });
    } else {
      const item = turns.get(id);
      if (!item || !msg.outcomeJson) continue;
      try {
        item.answer = outcome.parse(JSON.parse(msg.outcomeJson));
        item.error = undefined;
      } catch {
        item.error = "Saved result could not be validated.";
      }
    }
  }
  return [...turns.values()];
}

export function useChat(owner?: string) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const active = useRef<AbortController | null>(null);
  useEffect(
    () => () => {
      active.current?.abort();
      active.current = null;
    },
    [],
  );
  const stop = useCallback(() => {
    active.current?.abort();
    active.current = null;
    setNotice("");
    setBusy(false);
    setTurns((rows) =>
      rows.map((t) =>
        t.streaming
          ? {
              ...t,
              stage: null,
              streaming: false,
              answer: null,
              error: "Stopped. No answer displayed.",
            }
          : t,
      ),
    );
  }, []);
  const reset = useCallback(() => {
    stop();
    setConversationId(null);
    setTurns([]);
    setNotice("");
  }, [stop]);
  const send = useCallback(
    (query: string, rewrite = false) => {
      const q = query.trim();
      if (!q || active.current) return;
      const id = crypto.randomUUID();
      const ctrl = new AbortController();
      active.current = ctrl;
      const current = () => active.current === ctrl;
      const update = (data: Partial<Turn>) => {
        if (current())
          setTurns((prev) =>
            prev.map((t) => (t.id === id ? { ...t, ...data } : t)),
          );
      };
      setNotice("");
      setBusy(true);
      setTurns((prev) => [
        ...prev,
        { id, query: q, answer: null, stage: "searching", streaming: true },
      ]);
      streamChat(
        q,
        rewrite,
        conversationId,
        (stage) => update({ stage }),
        (cid) => {
          if (current()) setConversationId(cid);
        },
        ctrl.signal,
        owner,
      )
        .then((answer) => update({ answer, stage: null, streaming: false }))
        .catch((err) =>
          update({
            answer: null,
            stage: null,
            streaming: false,
            error:
              err.message === "persistence"
                ? "Could not save the response. Check your session and retry."
                : /^(Session expired|Please wait)/.test(err.message)
                  ? err.message
                  : "The assistant is unavailable or the connection was interrupted. Please try again.",
          }),
        )
        .finally(() => {
          if (current()) {
            setBusy(false);
            active.current = null;
          }
        });
    },
    [conversationId, owner],
  );
  const load = useCallback(
    async (id: string) => {
      stop();
      const ctrl = new AbortController();
      active.current = ctrl;
      setBusy(true);
      setNotice("Loading conversation…");
      try {
        const messages = await loadConversationMessages(id, ctrl.signal);
        if (active.current !== ctrl) return;
        setTurns(messagesToTurns(messages));
        setConversationId(id);
        setNotice("");
      } catch {
        if (active.current === ctrl)
          setNotice(
            "Could not open this conversation. Check your session and retry.",
          );
      } finally {
        if (active.current === ctrl) {
          active.current = null;
          setBusy(false);
        }
      }
    },
    [stop],
  );
  return { turns, busy, conversationId, notice, send, stop, reset, load };
}
