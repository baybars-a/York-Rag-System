import { expect, it } from "vitest";
import { readTurn, frame, outcome, refusal } from "@/lib/outcome";
import { configuredOrigin } from "@/lib/origin";
import { prisma } from "@/lib/prisma";
import { getConversationWithMessages, storeTurn } from "@/lib/conversations";

const body = (input: string) =>
  new ReadableStream<Uint8Array>({
    start(c) {
      const bytes = new TextEncoder().encode(input);
      for (let i = 0; i < bytes.length; i += 7)
        c.enqueue(bytes.slice(i, i + 7));
      c.close();
    },
  });
const no = {
  status: "refused",
  reason: "model",
  answer: refusal,
  refused: true,
  sources: [],
  confidence: 0,
};
it("uses exactly the first final state, ignores provisional text and rejects EOF", async () => {
  const prefix = frame("token", { text: "premature advice" });
  const result = await readTurn(
    body(prefix + frame("done", no) + frame("error", {})),
    () => {},
  );
  expect(result).toEqual(no);
  await expect(readTurn(body(prefix), () => {})).rejects.toThrow("Incomplete");
  for (const invalid of [
    { ...no, refused: false },
    { ...no, answer: "prose " + refusal },
    { ...no, sources: [{}] },
  ])
    expect(outcome.safeParse(invalid).success).toBe(false);
});
it("limits plain HTTP to loopback and rejects non-origin URLs", () => {
  expect(configuredOrigin("https://example.org")?.host).toBe("example.org");
  expect(configuredOrigin("http://example.org")).toBeNull();
  expect(configuredOrigin("https://example.org/extra")).toBeNull();
});
it("paginates by timestamp and id without dropping the newest turn", async () => {
  const user = await prisma.user.create({
    data: { email: crypto.randomUUID() + "@example.invalid" },
  });
  try {
    const id = await storeTurn(user.id, null, "Q", outcome.parse(no));
    const createdAt = new Date(Date.now() + 5000);
    await prisma.message.createMany({
      data: Array.from({ length: 202 }, (_, i) => ({
        id: id + "-" + String(i).padStart(3, "0"),
        createdAt,
        role: "user" as const,
        content: String(i),
        conversationId: id,
      })),
    });
    const page = await getConversationWithMessages(user.id, id);
    expect(page!.messages.at(-1)!.content).toBe("201");
    expect(page!.messages.length).toBe(200);
    const old = await getConversationWithMessages(user.id, id, {
      cursor: page!.nextCursor!,
    });
    expect(old!.messages).toHaveLength(4);
    expect(outcome.parse(JSON.parse(old!.messages[1].outcomeJson!))).toEqual(
      no,
    );
    expect(
      new Set([...old!.messages, ...page!.messages].map((m) => m.id)).size,
    ).toBe(204);
  } finally {
    await prisma.user.delete({ where: { id: user.id } });
  }
});
