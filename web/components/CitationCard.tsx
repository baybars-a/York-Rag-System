"use client";

import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import type { Source } from "@/lib/types";

function prettyTitle(file: string): string {
  const t = file
    .replace(/\.[a-z0-9]+$/i, "")
    .replace(/^\d+[_-]?/, "")
    .replace(/_/g, " ")
    .trim();
  return t ? t.replace(/\b\w/g, (c) => c.toUpperCase()) : file;
}

export function CitationCard({ source, index }: { source: Source; index: number }) {
  const [open, setOpen] = useState(false);
  const pct = Math.round((source.score ?? 0) * 100);
  const low = pct < 50;
  const dot = low ? "var(--caution)" : "var(--grounded)";

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: index * 0.07, duration: 0.35, ease: [0.2, 0.8, 0.2, 1] }}
      className="overflow-hidden rounded-xl border border-line bg-surface"
    >
      <button
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-center gap-3 px-4 py-3 text-left"
      >
        <span className="h-2 w-2 shrink-0 rounded-full" style={{ background: dot }} />
        <span className="min-w-0 flex-1">
          <span className="block truncate font-display text-[15px] font-semibold text-ink">
            {prettyTitle(source.file_name)}
          </span>
          <span className="block truncate font-mono text-xs text-ink-soft">
            {source.section_id || `page ${source.page_number}`} · {source.chunk_id}
          </span>
        </span>
        <span
          className="shrink-0 rounded-full bg-surface-sunk px-2 py-0.5 font-mono text-xs"
          style={{ color: low ? "var(--caution)" : "var(--york-ink)" }}
        >
          {pct}%
        </span>
        <span className={`shrink-0 text-ink-faint transition-transform ${open ? "rotate-90" : ""}`}>
          ›
        </span>
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.25, ease: [0.2, 0.8, 0.2, 1] }}
            className="border-t border-line"
          >
            <p className="px-4 py-3 font-display text-[15px] italic leading-relaxed text-ink-soft">
              &ldquo;{source.text_preview}&rdquo;
            </p>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  );
}
