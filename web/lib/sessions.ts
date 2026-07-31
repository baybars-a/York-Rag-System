import { randomBytes } from "node:crypto";
import { prisma } from "@/lib/prisma";

/**
 * Server-side session records backing revocable JWT sessions.
 *
 * The Credentials provider forces `session.strategy = "jwt"`, so Auth.js will not
 * use database sessions on its own: the cookie is a self-contained signed token
 * and nothing on the server is consulted to decide whether it is still valid.
 * That is why a stolen token stayed usable until it expired — there was no place
 * to say "not this one, not any more".
 *
 * This adds that place. Each sign-in writes a Session row and stamps its id into
 * the JWT as `sid`; every request checks the row still exists and has not
 * expired. Revoking is a delete.
 *
 * The cost is one indexed lookup per authenticated request. That is the price of
 * revocability with stateless tokens, and it is the reason to keep the check as
 * cheap as it is here rather than loading the user.
 */

const SESSION_TTL_MS = 60 * 60 * 24 * 7 * 1000; // matches auth.ts session.maxAge

export function newSessionToken(): string {
  return randomBytes(32).toString("hex");
}

export async function createSession(userId: string): Promise<string> {
  const sessionToken = newSessionToken();
  await prisma.session.create({
    data: {
      sessionToken,
      userId,
      expires: new Date(Date.now() + SESSION_TTL_MS),
    },
  });
  return sessionToken;
}

/**
 * True when the token names a live session belonging to `userId`.
 *
 * Checks ownership as well as existence: a token whose `sid` was swapped for
 * another user's live session must not authenticate as either party.
 */
export async function isSessionValid(
  sessionToken: string | undefined,
  userId: string | undefined,
): Promise<boolean> {
  if (!sessionToken || !userId) return false;
  const row = await prisma.session.findUnique({
    where: { sessionToken },
    select: { userId: true, expires: true },
  });
  if (!row) return false;
  if (row.userId !== userId) return false;
  return row.expires > new Date();
}

/** Revoke one session (this device). Idempotent. */
export async function revokeSession(sessionToken: string): Promise<void> {
  await prisma.session.deleteMany({ where: { sessionToken } });
}

/** Revoke every session for a user (sign out everywhere / after a breach). */
export async function revokeAllUserSessions(userId: string): Promise<number> {
  const { count } = await prisma.session.deleteMany({ where: { userId } });
  return count;
}

export function listUserSessions(userId: string) {
  return prisma.session.findMany({
    where: { userId, expires: { gt: new Date() } },
    select: { sessionToken: true, expires: true },
    orderBy: { expires: "desc" },
  });
}

/** Housekeeping: expired rows are dead weight, not a security issue. */
export async function pruneExpiredSessions(): Promise<number> {
  const { count } = await prisma.session.deleteMany({
    where: { expires: { lte: new Date() } },
  });
  return count;
}
