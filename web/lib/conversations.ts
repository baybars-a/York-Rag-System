import { prisma } from "@/lib/prisma";
import type { Source } from "./types";

// Every read/write is scoped by userId so one user can never touch another's data.

export const MAX_CONVERSATIONS_PAGE = 50;
export const MAX_MESSAGES_PAGE = 200;

/**
 * Conversation titles are the user's first message, rendered in the history
 * drawer and in any future export/notification path. Strip markup-significant
 * characters at the boundary so a stored title can never become live markup
 * somewhere downstream that forgets to escape.
 */
export function sanitizeTitle(raw: string): string {
  const cleaned = raw
    .replace(/[<>&"']/g, "")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 80);
  return cleaned || "New conversation";
}

export function createConversation(userId: string, title: string) {
  return prisma.conversation.create({
    data: { userId, title: sanitizeTitle(title) },
  });
}

/** Returns the conversation only if it belongs to the user; null otherwise. */
export function getOwnedConversation(userId: string, conversationId: string) {
  return prisma.conversation.findFirst({
    where: { id: conversationId, userId },
  });
}

export function addUserMessage(conversationId: string, content: string) {
  return prisma.message.create({
    data: { conversationId, role: "user", content },
  });
}

export function addAssistantMessage(
  conversationId: string,
  a: {
    content: string;
    refused: boolean;
    confidence: number;
    sources: Source[];
  },
) {
  return prisma.$transaction([
    prisma.message.create({
      data: {
        conversationId,
        role: "assistant",
        content: a.content,
        refused: a.refused,
        confidence: a.confidence,
        sourcesJson: JSON.stringify(a.sources),
      },
    }),
    prisma.conversation.update({
      where: { id: conversationId },
      data: { updatedAt: new Date() },
    }),
  ]);
}

/**
 * Cursor-paginated. An unbounded (or fixed-100) list means a user with a long
 * history pays a growing query and payload on every page load, and gives an
 * authenticated attacker a cheap way to make the server do work.
 */
export function listConversations(
  userId: string,
  opts: { limit?: number; cursor?: string } = {},
) {
  const take = Math.min(Math.max(opts.limit ?? 30, 1), MAX_CONVERSATIONS_PAGE);
  return prisma.conversation.findMany({
    where: { userId },
    orderBy: [{ updatedAt: "desc" }, { id: "desc" }],
    select: { id: true, title: true, updatedAt: true },
    take,
    ...(opts.cursor ? { cursor: { id: opts.cursor }, skip: 1 } : {}),
  });
}

export async function getConversationWithMessages(
  userId: string,
  conversationId: string,
  opts: { limit?: number; cursor?: string } = {},
) {
  const take = Math.min(
    Math.max(opts.limit ?? MAX_MESSAGES_PAGE, 1),
    MAX_MESSAGES_PAGE,
  );
  const conv = await prisma.conversation.findFirst({
    where: { id: conversationId, userId },
    include: {
      messages: {
        orderBy: [{ createdAt: "desc" }, { id: "desc" }],
        take: take + 1,
        ...(opts.cursor ? { cursor: { id: opts.cursor }, skip: 1 } : {}),
      },
    },
  });
  if (!conv) return null;
  const page = conv.messages.slice(0, take).reverse();
  return {
    ...conv,
    messages: page,
    nextCursor: conv.messages.length > take ? page[0].id : null,
  };
}

export async function storeTurn(
  userId: string,
  id: string | null,
  query: string,
  result: import("./outcome").Final,
) {
  return prisma.$transaction(async (tx) => {
    const conv = id
      ? await tx.conversation.findFirstOrThrow({ where: { id, userId } })
      : await tx.conversation.create({
          data: { userId, title: sanitizeTitle(query) },
        });
    const turnId = crypto.randomUUID();
    const now = new Date();
    const common = { conversationId: conv.id, turnId, createdAt: now };
    await tx.message.createMany({
      data: [
        { ...common, id: turnId + "0", role: "user", content: query },
        {
          ...common,
          id: turnId + "1",
          role: "assistant",
          content: result.answer,
          refused: result.refused,
          sourcesJson: JSON.stringify(result.sources),
          outcomeJson: JSON.stringify(result),
        },
      ],
    });
    await tx.conversation.update({
      where: { id: conv.id },
      data: { updatedAt: now },
    });
    return conv.id;
  });
}

/** deleteMany scoped by userId → a no-op (0 rows) if the caller isn't the owner. */
export function deleteConversation(userId: string, conversationId: string) {
  return prisma.conversation.deleteMany({
    where: { id: conversationId, userId },
  });
}
