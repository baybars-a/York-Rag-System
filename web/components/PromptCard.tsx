"use client";

import { motion } from "framer-motion";

export function PromptCard({
  label,
  index,
  onClick,
}: {
  label: string;
  index: number;
  onClick: () => void;
}) {
  return (
    <motion.button
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: 0.15 + index * 0.07, duration: 0.4, ease: [0.2, 0.8, 0.2, 1] }}
      onClick={onClick}
      className="group flex w-full items-center justify-between gap-3 rounded-xl border border-line bg-surface px-4 py-3.5 text-left transition-colors hover:border-york/50 hover:bg-surface-sunk"
    >
      <span className="text-[15px] text-ink">{label}</span>
      <span
        aria-hidden="true"
        className="text-ink-faint transition group-hover:translate-x-0.5 group-hover:text-york"
      >
        →
      </span>
    </motion.button>
  );
}
