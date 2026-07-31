import { describe, it, expect, beforeAll, afterAll } from "vitest";
import { prisma } from "@/lib/prisma";
import {
  createSession,
  isSessionValid,
  revokeSession,
  revokeAllUserSessions,
  listUserSessions,
  pruneExpiredSessions,
} from "@/lib/sessions";

// The invariant that makes JWT sessions revocable: a token only authenticates
// while its Session row is alive and belongs to the claimed user.
describe("server-side session revocation", () => {
  let userA: string;
  let userB: string;

  beforeAll(async () => {
    const a = await prisma.user.create({ data: { email: `sa_${Date.now()}@t.local` } });
    const b = await prisma.user.create({ data: { email: `sb_${Date.now()}@t.local` } });
    userA = a.id;
    userB = b.id;
  });

  afterAll(async () => {
    await prisma.user.deleteMany({ where: { id: { in: [userA, userB] } } });
  });

  it("a freshly created session validates", async () => {
    const sid = await createSession(userA);
    expect(await isSessionValid(sid, userA)).toBe(true);
  });

  it("revoking a session immediately invalidates its token", async () => {
    const sid = await createSession(userA);
    expect(await isSessionValid(sid, userA)).toBe(true);
    await revokeSession(sid);
    expect(await isSessionValid(sid, userA)).toBe(false);
  });

  it("a session is bound to its owner", async () => {
    // A token whose sid was swapped for another user's live session must not
    // authenticate as either party.
    const sid = await createSession(userA);
    expect(await isSessionValid(sid, userB)).toBe(false);
  });

  it("unknown and missing tokens never validate", async () => {
    expect(await isSessionValid("does-not-exist", userA)).toBe(false);
    expect(await isSessionValid(undefined, userA)).toBe(false);
    expect(await isSessionValid("whatever", undefined)).toBe(false);
  });

  it("expired sessions do not validate even though the row exists", async () => {
    const sessionToken = `expired-${Math.random()}`;
    await prisma.session.create({
      data: { sessionToken, userId: userA, expires: new Date(Date.now() - 1000) },
    });
    expect(await isSessionValid(sessionToken, userA)).toBe(false);
  });

  it("sign out everywhere revokes all of a user's sessions and no one else's", async () => {
    const a1 = await createSession(userA);
    const a2 = await createSession(userA);
    const b1 = await createSession(userB);

    const revoked = await revokeAllUserSessions(userA);
    expect(revoked).toBeGreaterThanOrEqual(2);

    expect(await isSessionValid(a1, userA)).toBe(false);
    expect(await isSessionValid(a2, userA)).toBe(false);
    // userB is untouched — revocation must not be a denial-of-service on others.
    expect(await isSessionValid(b1, userB)).toBe(true);
  });

  it("listUserSessions returns only live sessions", async () => {
    await revokeAllUserSessions(userA);
    const live = await createSession(userA);
    await prisma.session.create({
      data: {
        sessionToken: `stale-${Math.random()}`,
        userId: userA,
        expires: new Date(Date.now() - 1000),
      },
    });
    const rows = await listUserSessions(userA);
    expect(rows.map((r) => r.sessionToken)).toEqual([live]);
  });

  it("pruning removes expired rows and keeps live ones", async () => {
    await revokeAllUserSessions(userA);
    const live = await createSession(userA);
    await prisma.session.create({
      data: {
        sessionToken: `prune-${Math.random()}`,
        userId: userA,
        expires: new Date(Date.now() - 1000),
      },
    });
    await pruneExpiredSessions();
    expect(await isSessionValid(live, userA)).toBe(true);
    const remaining = await prisma.session.findMany({ where: { userId: userA } });
    expect(remaining).toHaveLength(1);
  });

  it("session tokens are unguessable", async () => {
    const tokens = await Promise.all([
      createSession(userB),
      createSession(userB),
      createSession(userB),
    ]);
    expect(new Set(tokens).size).toBe(3);
    for (const t of tokens) expect(t).toMatch(/^[0-9a-f]{64}$/);
  });
});
