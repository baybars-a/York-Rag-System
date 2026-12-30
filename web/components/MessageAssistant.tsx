"use client";

import type { Turn } from "@/lib/types";
import { RetrievalStatus } from "./RetrievalStatus";
import { GroundingBadge } from "./GroundingBadge";
import { CitationList } from "./CitationList";

export function MessageAssistant({ turn }: { turn: Turn }) {
  const { answer, stage, error } = turn;
  return (
    <div className="min-w-0 py-1" aria-live="polite">
      {stage && <RetrievalStatus stage={stage} />}
      {error && (
        <p role="alert" className="text-sm text-ink">
          {error}
        </p>
      )}
      {!error && answer && (
        <>
          <GroundingBadge
            status={answer.status}
            count={answer.sources.length}
          />
          {answer.status === "answer" && (
            <>
              <p className="mt-3 text-sm text-ink-soft">
                Unofficial snapshot. Check the original policy for context,
                dates and exceptions. Relevance and completeness have not been
                independently verified.
              </p>
              <CitationList sources={answer.sources} />
            </>
          )}
          <div className="prose-answer mt-3 whitespace-pre-wrap text-ink">
            {answer.answer}
          </div>
        </>
      )}
    </div>
  );
}
