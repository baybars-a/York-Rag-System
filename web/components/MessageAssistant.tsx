"use client";

import ReactMarkdown from "react-markdown";
import type { Turn } from "@/lib/types";
import { RetrievalStatus } from "./RetrievalStatus";
import { GroundingBadge } from "./GroundingBadge";
import { CitationList } from "./CitationList";

export function MessageAssistant({ turn }: { turn: Turn }) {
  const { answer, stage, streaming, error } = turn;

  return (
    <div className="py-1">
      {stage && (
        <div className="mb-2">
          <RetrievalStatus stage={stage} />
        </div>
      )}

      {error ? (
        <p className="text-sm text-caution">{error}</p>
      ) : (
        <>
          {answer.text && (
            <div className={`prose-answer text-ink ${streaming ? "stream-caret" : ""}`}>
              <ReactMarkdown>{answer.text}</ReactMarkdown>
            </div>
          )}

          {!streaming && answer.text && (
            <div className="mt-3">
              <GroundingBadge refused={answer.refused} count={answer.sources.length} />
            </div>
          )}

          {!streaming && !answer.refused && <CitationList sources={answer.sources} />}
        </>
      )}
    </div>
  );
}
