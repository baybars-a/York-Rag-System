"use client";

import { useRef, useState, type KeyboardEvent } from "react";

export function Composer({
  onSend,
  busy,
  onStop,
}: {
  onSend: (q: string) => void;
  busy: boolean;
  onStop: () => void;
}) {
  const [value, setValue] = useState("");
  const ref = useRef<HTMLTextAreaElement>(null);

  const submit = () => {
    const v = value.trim();
    if (!v || busy) return;
    onSend(v);
    setValue("");
    if (ref.current) ref.current.style.height = "auto";
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  };

  const grow = () => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  };

  return (
    <div className="mx-auto w-full max-w-3xl px-4">
      <div className="flex items-end gap-2 rounded-2xl border border-line bg-surface p-2 shadow-[var(--shadow-soft)] transition-colors focus-within:border-york/60">
        <textarea
          ref={ref}
          rows={1}
          value={value}
          onChange={(e) => {
            setValue(e.target.value);
            grow();
          }}
          onKeyDown={onKeyDown}
          placeholder="Ask about York's policies…"
          aria-label="Ask about York's policies"
          className="max-h-[200px] flex-1 resize-none bg-transparent px-3 py-2 text-[15px] leading-relaxed text-ink outline-none placeholder:text-ink-faint"
        />
        {busy ? (
          <button
            onClick={onStop}
            aria-label="Stop generating"
            className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-surface-sunk text-ink-soft transition hover:text-ink"
          >
            <span className="block h-3 w-3 rounded-[3px] bg-current" />
          </button>
        ) : (
          <button
            onClick={submit}
            disabled={!value.trim()}
            aria-label="Send"
            className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-york text-white transition disabled:cursor-not-allowed disabled:opacity-30"
          >
            <svg viewBox="0 0 24 24" className="h-[18px] w-[18px]" fill="none" stroke="currentColor" strokeWidth="2">
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 19V5M6 11l6-6 6 6" />
            </svg>
          </button>
        )}
      </div>
    </div>
  );
}
