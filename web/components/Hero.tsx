"use client";

import { motion } from "framer-motion";
import { PromptCard } from "./PromptCard";

const STARTERS = [
  {
    title: "Academic accommodations",
    query: "How do I get academic accommodation for a disability?",
  },
  {
    title: "Grade appeals",
    query: "What's the process to appeal or reappraise a grade?",
  },
  {
    title: "Research ethics",
    query: "Do I need ethics approval to run a study with human participants?",
  },
  {
    title: "Employment policies",
    query: "What are the rules on hybrid and remote work for staff?",
  },
];

const ease = [0.2, 0.8, 0.2, 1] as const;

export function Hero({ onPick }: { onPick: (q: string) => void }) {
  return (
    <div className="relative mx-auto flex min-h-[62vh] max-w-3xl flex-col items-center justify-center px-4 py-12 text-center">
      {/* Placeholder hero atmosphere — replace with a desaturated Keele-campus photo. */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 -z-10 opacity-70"
        style={{
          background:
            "radial-gradient(60% 55% at 50% 30%, color-mix(in oklab, var(--terracotta) 12%, transparent), transparent 70%)",
        }}
      />
      <motion.h1
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, ease }}
        className="font-display text-4xl font-semibold leading-[1.08] tracking-tight text-ink sm:text-5xl"
      >
        How can I help you navigate
        <br className="hidden sm:block" /> York University&rsquo;s policies?
      </motion.h1>
      <motion.p
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.08, duration: 0.5, ease }}
        className="mt-4 max-w-xl text-[17px] leading-relaxed text-ink-soft"
      >
        Search policy excerpts. Ask one complete question at a time.
      </motion.p>
      <div className="mt-9 grid w-full gap-3 sm:grid-cols-2">
        {STARTERS.map((s, i) => (
          <PromptCard
            key={s.title}
            index={i}
            label={s.title}
            onClick={() => onPick(s.query)}
          />
        ))}
      </div>
      <p className="mt-8 text-xs text-ink-faint">
        Unofficial · not affiliated with or endorsed by York University
      </p>
    </div>
  );
}
