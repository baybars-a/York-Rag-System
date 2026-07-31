import { handlers } from "@/auth";

// Argon2 + Prisma are native modules — must run in the Node.js runtime.
export const runtime = "nodejs";

export const { GET, POST } = handlers;
