import { configuredOrigin } from "@/lib/origin";
import NextAuth from "next-auth";
import { PrismaAdapter } from "@auth/prisma-adapter";
import Credentials from "next-auth/providers/credentials";
import Google from "next-auth/providers/google";
import type { Provider } from "next-auth/providers";

import { prisma } from "@/lib/prisma";
import { verifyPassword, DUMMY_HASH } from "@/lib/password";
import { credentialsSchema } from "@/lib/validation";
import { createSession, isSessionValid, revokeSession } from "@/lib/sessions";

const providers: Provider[] = [
  Credentials({
    credentials: { email: {}, password: {} },
    authorize: async (raw) => {
      const parsed = credentialsSchema.safeParse(raw);
      if (!parsed.success) {
        // Spend the same time as a real verify to avoid a timing oracle.
        await verifyPassword(DUMMY_HASH, "invalid");
        return null;
      }
      const { email, password } = parsed.data;
      const user = await prisma.user.findUnique({ where: { email } });
      // Always verify — against the real hash or a dummy — so present/absent
      // accounts are indistinguishable by timing (anti-enumeration).
      const ok = await verifyPassword(
        user?.passwordHash ?? DUMMY_HASH,
        password,
      );
      if (!user || !user.passwordHash || !ok) return null;
      return { id: user.id, email: user.email, name: user.name ?? undefined };
    },
  }),
];

// Google is added only when configured — a clean provider abstraction. Adding
// GitHub/Microsoft later is the same shape.
if (process.env.AUTH_GOOGLE_ID && process.env.AUTH_GOOGLE_SECRET) {
  providers.push(Google({ allowDangerousEmailAccountLinking: false }));
}

export const { handlers, auth, signIn, signOut } = NextAuth({
  adapter: PrismaAdapter(prisma),
  // Credentials requires JWT sessions. Cookies are HttpOnly + SameSite=Lax and
  // Secure in production by default. Short lifetime; rotates on each sign-in.
  // The token is made revocable by pairing it with a Session row — see
  // lib/sessions.ts and the callbacks below.
  session: {
    strategy: "jwt",
    maxAge: 60 * 60 * 24 * 7,
    updateAge: 60 * 60 * 24,
  },
  // Trusting the Host header unconditionally lets an attacker-supplied Host
  // steer callback/redirect URL construction. In production, set AUTH_URL
  // explicitly instead of inferring the origin from the request.
  trustHost: process.env.NODE_ENV !== "production" || !!configuredOrigin(),
  providers,
  pages: { signIn: "/signin", error: "/signin" },
  callbacks: {
    async jwt({ token, user }) {
      // `user` is present only on the initial sign-in. Mint the server-side
      // session record then, and carry its id in the token from there on.
      if (user?.id) {
        token.uid = user.id;
        token.sid = await createSession(user.id);
      }
      return token;
    },
    async session({ session, token }) {
      const uid = typeof token.uid === "string" ? token.uid : undefined;
      const sid = typeof token.sid === "string" ? token.sid : undefined;

      // A token whose session row is gone (signed out elsewhere, revoked after a
      // breach) or expired must not authenticate. Leaving `session.user.id`
      // unset is what de-authenticates: every route reads it and 401s when it is
      // missing.
      if (!uid || !(await isSessionValid(sid, uid))) {
        return { ...session, user: { ...session.user, id: undefined } };
      }
      session.user.id = uid;
      return session;
    },
  },
  events: {
    async signOut(message) {
      // Signing out drops the server-side record, so the cookie is dead even if
      // it was copied before the browser cleared it.
      const sid =
        "token" in message && typeof message.token?.sid === "string"
          ? message.token.sid
          : undefined;
      if (sid) await revokeSession(sid);
    },
  },
});
