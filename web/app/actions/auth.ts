"use server";

import { AuthError } from "next-auth";
import { auth, signIn, signOut } from "@/auth";
import { revokeAllUserSessions } from "@/lib/sessions";
import { prisma } from "@/lib/prisma";
import { hashPassword } from "@/lib/password";
import { withHashLimit } from "@/lib/hash-semaphore";
import { signupSchema, credentialsSchema } from "@/lib/validation";
import { rateLimit } from "@/lib/rate-limit";
import { getClientIp } from "@/lib/request";

export type ActionState = { error?: string; ok?: boolean };

const GENERIC_AUTH_ERROR = "Invalid email or password.";
const RATE_LIMITED = "Too many attempts. Please try again in a few minutes.";

export async function signUpAction(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const ip = await getClientIp();
  if (!rateLimit(`signup:${ip}`, 5, 15 * 60_000).ok) return { error: RATE_LIMITED };

  const parsed = signupSchema.safeParse({
    email: formData.get("email"),
    password: formData.get("password"),
    name: formData.get("name") || undefined,
  });
  // Format issues (password too short, bad email) are safe to surface — they
  // reveal nothing about which accounts exist.
  if (!parsed.success) {
    return { error: parsed.error.issues[0]?.message ?? "Please check your details." };
  }
  const { email, password, name } = parsed.data;

  // Hash unconditionally, BEFORE the existence check. Hashing only for new
  // emails made the response ~100ms slower for available addresses than for
  // taken ones — a timing oracle that gave away exactly what the identical
  // response bodies were meant to hide.
  const passwordHash = await withHashLimit(() => hashPassword(password));

  const existing = await prisma.user.findUnique({ where: { email } });
  if (!existing) {
    await prisma.user.create({ data: { email, name, passwordHash } });
  }
  // The hash is discarded when the account already exists; the work was spent
  // to keep the two paths indistinguishable.
  return { ok: true };
}

export async function signInAction(_prev: ActionState, formData: FormData): Promise<ActionState> {
  const ip = await getClientIp();
  if (!rateLimit(`signin:${ip}`, 8, 5 * 60_000).ok) return { error: RATE_LIMITED };

  const parsed = credentialsSchema.safeParse({
    email: formData.get("email"),
    password: formData.get("password"),
  });
  if (!parsed.success) return { error: GENERIC_AUTH_ERROR };

  try {
    await signIn("credentials", {
      email: parsed.data.email,
      password: parsed.data.password,
      redirectTo: "/",
    });
  } catch (err) {
    // AuthError = bad credentials → generic message. Anything else (notably the
    // NEXT_REDIRECT thrown on success) must propagate.
    if (err instanceof AuthError) return { error: GENERIC_AUTH_ERROR };
    throw err;
  }
  return {};
}

export async function signOutAction(): Promise<void> {
  await signOut({ redirectTo: "/" });
}

/**
 * Revoke every session for the current user, on every device.
 *
 * The action a user needs after "I think someone has my password". Without
 * server-side session records this was impossible: changing the password left
 * existing JWTs valid until they expired.
 */
export async function signOutEverywhereAction(): Promise<void> {
  const session = await auth();
  const userId = session?.user?.id;
  if (userId) await revokeAllUserSessions(userId);
  await signOut({ redirectTo: "/" });
}
