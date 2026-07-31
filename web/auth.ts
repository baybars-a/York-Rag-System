import NextAuth from "next-auth";
import { PrismaAdapter } from "@auth/prisma-adapter";
import Credentials from "next-auth/providers/credentials";
import Google from "next-auth/providers/google";
import type { Provider } from "next-auth/providers";

import { prisma } from "@/lib/prisma";
import { verifyPassword, DUMMY_HASH } from "@/lib/password";
import { credentialsSchema } from "@/lib/validation";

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
      const ok = await verifyPassword(user?.passwordHash ?? DUMMY_HASH, password);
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
  // NOTE: JWT sessions cannot be revoked server-side — a stolen token stays
  // valid until it expires. See "Known Limitations" in the README.
  session: { strategy: "jwt", maxAge: 60 * 60 * 24 * 7, updateAge: 60 * 60 * 24 },
  // Trusting the Host header unconditionally lets an attacker-supplied Host
  // steer callback/redirect URL construction. In production, set AUTH_URL
  // explicitly instead of inferring the origin from the request.
  trustHost: process.env.NODE_ENV !== "production",
  providers,
  pages: { signIn: "/signin", error: "/signin" },
  callbacks: {
    jwt({ token, user }) {
      if (user?.id) token.uid = user.id;
      return token;
    },
    session({ session, token }) {
      if (typeof token.uid === "string") session.user.id = token.uid;
      return session;
    },
  },
});
