import type { Stage } from "@/lib/types";

const LABELS: Record<Stage, string> = {
  searching: "Searching policies",
  ranking: "Ranking relevant sections",
  generating: "Writing grounded response",
};

export function RetrievalStatus({ stage }: { stage: Stage }) {
  return (
    <div className="flex items-center gap-2 text-sm text-ink-soft" aria-live="polite">
      <span className="relative flex h-1.5 w-1.5">
        <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-york opacity-60" />
        <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-york" />
      </span>
      {LABELS[stage]}…
    </div>
  );
}
