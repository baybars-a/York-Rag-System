"use client";

import { useState } from "react";
import type { Source } from "@/lib/types";

function original(value?: string | null) {
  if (!value) return;
  try {
    const url = new URL(value);
    if (
      url.protocol === "https:" &&
      /(^|\.)yorku\.ca$/.test(url.hostname) &&
      !url.username &&
      !url.password &&
      !url.port
    )
      return url.href;
  } catch {
    return;
  }
}

export function CitationCard({
  source,
  index,
}: {
  source: Source;
  index: number;
}) {
  const [open, setOpen] = useState(false);
  const href = original(source.url);
  return (
    <div className="rounded-xl border border-line bg-surface [overflow-wrap:anywhere]">
      <button
        type="button"
        className="w-full px-4 py-3 text-left"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        <span className="font-semibold">
          [{index + 1}] {source.title || source.file_name}
        </span>
        {typeof source.page_number === "number" && (
          <span> · page {source.page_number}</span>
        )}
        {source.section_id && <span> · {source.section_id}</span>}
        <span className="ml-3 text-sm underline">
          {open ? "Hide passage" : "Read passage"}
        </span>
      </button>
      {open && (
        <div className="space-y-3 border-t border-line px-4 py-4">
          <blockquote className="whitespace-pre-wrap">
            {source.text_preview}
          </blockquote>
          <p className="font-mono text-xs">
            {source.file_name} · {source.chunk_id} · snapshot {source.snapshot}
            {source.start != null &&
              source.end != null &&
              " · characters " + source.start + "–" + source.end}
          </p>
          {href ? (
            <a
              className="underline"
              href={href}
              rel="noopener noreferrer"
              target="_blank"
            >
              Open original policy
            </a>
          ) : (
            <span className="text-sm">Original link unavailable</span>
          )}
        </div>
      )}
    </div>
  );
}
