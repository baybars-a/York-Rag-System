import type { DefaultSession } from "next-auth";

declare module "next-auth" {
  interface Session {
    // `id` is optional because the session callback deliberately omits it when
    // the backing Session row has been revoked — that omission is what
    // de-authenticates a still-unexpired JWT. Callers must check it.
    user: { id?: string } & DefaultSession["user"];
  }
}

declare module "next-auth/jwt" {
  interface JWT {
    uid?: string;
    /** Server-side session id; see lib/sessions.ts. */
    sid?: string;
  }
}
