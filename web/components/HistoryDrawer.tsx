"use client";

import { useEffect, useState, useRef } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  listConversations,
  deleteConversation as apiDelete,
  type ConversationSummary,
} from "@/lib/api";

export function HistoryDrawer({
  open,
  onClose,
  onSelect,
  onDeleted,
  currentId,
}: {
  open: boolean;
  onClose: () => void;
  onSelect: (id: string) => void;
  onDeleted: () => void;
  currentId: string | null;
}) {
  // null = not loaded yet (shows "Loading…"); array = loaded.
  const selected = useRef(currentId);
  useEffect(() => {
    selected.current = currentId;
  }, [currentId]);
  const [items, setItems] = useState<ConversationSummary[] | null>(null);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [loadingMore, setLoadingMore] = useState(false);

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    listConversations()
      .then(({ items: page, nextCursor: cursor }) => {
        if (cancelled) return;
        setNotice("");
        setItems(page);
        setNextCursor(cursor);
      })
      .catch(() => {
        if (!cancelled)
          setNotice("Could not refresh history. Check your session.");
      });
    return () => {
      cancelled = true;
    };
  }, [open]);

  // The list is paginated server-side, so long histories load a page at a time.
  const loadMore = async () => {
    if (!nextCursor || loadingMore) return;
    setLoadingMore(true);
    try {
      const { items: page, nextCursor: cursor } =
        await listConversations(nextCursor);
      setItems((prev) => [...(prev ?? []), ...page]);
      setNextCursor(cursor);
    } catch {
      setNotice("Could not load more conversations.");
    } finally {
      setLoadingMore(false);
    }
  };

  const remove = async (id: string) => {
    try {
      await apiDelete(id);
      setItems((prev) => prev?.filter((c) => c.id !== id) ?? null);
      setNotice("");
      if (id === selected.current) {
        onDeleted();
        onClose();
      }
    } catch {
      setNotice("Could not delete conversation. Your history has been kept.");
    }
  };

  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 z-40 bg-ink/20"
            aria-hidden="true"
          />
          <motion.aside
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={{ duration: 0.26, ease: [0.2, 0.8, 0.2, 1] }}
            className="fixed inset-y-0 right-0 z-50 flex w-80 max-w-[85vw] flex-col border-l border-line bg-surface"
            role="dialog"
            aria-label="Conversation history"
          >
            <div className="flex items-center justify-between border-b border-line px-4 py-3">
              <span className="font-display text-[15px] font-semibold text-ink">
                Your conversations
              </span>
              <button
                onClick={onClose}
                aria-label="Close history"
                className="rounded-full px-2 text-ink-soft hover:text-ink"
              >
                ✕
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-2">
              {notice && <p role="alert">{notice}</p>}
              {items === null ? (
                notice ? null : (
                  <p className="p-3 text-sm text-ink-faint">Loading…</p>
                )
              ) : items.length === 0 ? (
                <p className="p-3 text-sm text-ink-faint">
                  No saved conversations yet.
                </p>
              ) : (
                items.map((c) => (
                  <div
                    key={c.id}
                    className={`group flex items-center gap-1 rounded-lg px-1 ${
                      c.id === currentId ? "bg-surface-sunk" : ""
                    }`}
                  >
                    <button
                      onClick={() => {
                        onSelect(c.id);
                        onClose();
                      }}
                      className="min-w-0 flex-1 truncate px-2 py-2 text-left text-sm text-ink hover:text-york-ink"
                    >
                      {c.title || "Untitled"}
                    </button>
                    <button
                      onClick={() => remove(c.id)}
                      aria-label="Delete conversation"
                      className="shrink-0 rounded px-2 py-1 text-ink-faint opacity-80 transition hover:text-caution group-hover:opacity-100"
                    >
                      ✕
                    </button>
                  </div>
                ))
              )}
              {nextCursor && (
                <button
                  onClick={loadMore}
                  disabled={loadingMore}
                  className="w-full rounded-lg px-3 py-2 text-sm text-ink-soft hover:text-ink disabled:opacity-50"
                >
                  {loadingMore ? "Loading…" : "Load older conversations"}
                </button>
              )}
            </div>
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}
