import { describe, it, expect, beforeAll, afterAll } from "vitest";
import { prisma } from "@/lib/prisma";
import { hashPassword } from "@/lib/password";
import {
  createConversation,
  getOwnedConversation,
  getConversationWithMessages,
  deleteConversation,
  addUserMessage,
} from "@/lib/conversations";

// The core authorization invariant: a user can only ever reach their own data.
describe("conversation authorization isolation", () => {
  let userA: string;
  let userB: string;
  let convA: string;

  beforeAll(async () => {
    const hash = await hashPassword("passphrase-for-tests");
    const a = await prisma.user.create({ data: { email: `a_${Date.now()}@t.local`, passwordHash: hash } });
    const b = await prisma.user.create({ data: { email: `b_${Date.now()}@t.local`, passwordHash: hash } });
    userA = a.id;
    userB = b.id;
    const conv = await createConversation(userA, "A's private conversation");
    convA = conv.id;
    await addUserMessage(convA, "a secret question");
  });

  afterAll(async () => {
    await prisma.user.deleteMany({ where: { id: { in: [userA, userB] } } });
  });

  it("the owner can fetch their conversation", async () => {
    const owned = await getOwnedConversation(userA, convA);
    expect(owned?.id).toBe(convA);
  });

  it("a different user cannot fetch it (returns null)", async () => {
    expect(await getOwnedConversation(userB, convA)).toBeNull();
    expect(await getConversationWithMessages(userB, convA)).toBeNull();
  });

  it("a different user cannot delete it (0 rows affected)", async () => {
    const bTries = await deleteConversation(userB, convA);
    expect(bTries.count).toBe(0);
    // Still there for the owner.
    expect(await getOwnedConversation(userA, convA)).not.toBeNull();
  });

  it("the owner can delete it, cascading its messages", async () => {
    const ownerDeletes = await deleteConversation(userA, convA);
    expect(ownerDeletes.count).toBe(1);
    const orphans = await prisma.message.count({ where: { conversationId: convA } });
    expect(orphans).toBe(0);
  });
});
