import { z } from "zod";

const source = z.object({
  file_name: z.string().min(1),
  chunk_id: z.string().min(1),
  snapshot: z.string().optional(),
  title: z.string().optional(),
  text_preview: z.string().min(1),
  section_id: z.string(),
  score: z.number(),
  page_number: z.union([z.number().int().positive(), z.literal("N/A")]),
  url: z.string().url().nullable().optional(),
  start: z.number().int().nonnegative().nullable().optional(),
  end: z.number().int().positive().nullable().optional(),
});

export const refusal =
  "I could not find sufficient evidence in the university policy corpus to answer confidently.";
export const outcome = z
  .object({
    status: z.enum(["answer", "refused", "clarify"]),
    answer: z.string().trim().min(1),
    reason: z.string().min(1),
    refused: z.boolean(),
    confidence: z.number(),
    sources: z.array(source),
  })
  .refine((d) => {
    if (d.refused !== (d.status === "refused")) return false;
    if (d.refused) return d.sources.length === 0 && d.answer === refusal;
    if (d.status === "clarify")
      return !d.sources.length && d.answer.endsWith("?");
    if (!d.sources.length || d.reason !== "extract") return false;
    const snapshot = d.sources[0].snapshot;
    return (
      !!snapshot &&
      d.sources.every((s) => s.snapshot === snapshot) &&
      d.answer ===
        d.sources
          .map((s, i) => "[" + (i + 1) + "] " + s.text_preview)
          .join("\n\n")
          .trim()
    );
  }, "Inconsistent answer or references");

export type Final = z.infer<typeof outcome>;
export type Source = z.infer<typeof source>;
export type Stage = "searching" | "ranking" | "generating";

export function frame(event: string, data: unknown) {
  return "event: " + event + "\ndata: " + JSON.stringify(data) + "\n\n";
}

/** Both clients ignore provisional tokens. Only a checked terminal result can be committed. */
export async function readTurn(
  body: ReadableStream<Uint8Array>,
  status: (stage: Stage) => void,
  meta?: (id: string) => void,
): Promise<Final> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const part = await reader.read();
      if (part.done) throw Error("Incomplete turn");
      buffer += decoder.decode(part.value, { stream: true });
      if (buffer.length > 512_000) throw Error("Oversized frame");
      buffer = buffer.replaceAll("\r\n", "\n");
      let end;
      while ((end = buffer.indexOf("\n\n")) >= 0) {
        const lines = buffer.slice(0, end).split("\n");
        buffer = buffer.slice(end + 2);
        const event = lines
          .find((l) => l.startsWith("event:"))
          ?.slice(6)
          .trim();
        const data = lines
          .filter((l) => l.startsWith("data:"))
          .map((l) => l.slice(5).replace(/^ /, ""))
          .join("\n");
        if (!event) continue;
        if (event === "error")
          throw Error(
            JSON.parse(data).reason === "persistence"
              ? "persistence"
              : "Turn failed",
          );
        if (event === "done") return outcome.parse(JSON.parse(data));
        if (event === "status")
          status(
            z
              .enum(["searching", "ranking", "generating"])
              .parse(JSON.parse(data).stage),
          );
        if (event === "meta" && meta)
          meta(z.string().min(1).parse(JSON.parse(data).conversationId));
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}
