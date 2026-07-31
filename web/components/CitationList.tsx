import type { Source } from "@/lib/types";
import { CitationCard } from "./CitationCard";

export function CitationList({ sources }: { sources: Source[] }) {
  if (!sources.length) return null;
  return (
    <div className="mt-4 max-w-[var(--measure)] space-y-2">
      {sources.map((s, i) => (
        <CitationCard key={`${s.chunk_id}-${i}`} source={s} index={i} />
      ))}
    </div>
  );
}
