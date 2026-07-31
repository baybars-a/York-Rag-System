import { z } from "zod";

// Email: normalized (lowercased, trimmed) and length-bounded (RFC max 254).
export const emailSchema = z.string().trim().toLowerCase().email().max(254);

// NIST-aligned: length carries most of the strength. The distinct-character
// check alone was near-useless — "aaaabbbbcccc" passes it — so require a
// minimum of character-class diversity on top of the length floor.
export const passwordSchema = z
  .string()
  .min(12, "Use at least 12 characters.")
  .max(128, "Keep it under 128 characters.")
  .refine((p) => new Set(p).size > 3, "Choose a less predictable password.")
  .refine(
    (p) => /[a-z]/.test(p) && /[A-Z]/.test(p) && /[0-9]/.test(p),
    "Include an uppercase letter, a lowercase letter, and a digit.",
  );

// Sign-up: full policy.
export const signupSchema = z.object({
  email: emailSchema,
  password: passwordSchema,
  name: z.string().trim().max(80).optional(),
});

// Sign-in: presence only (never reveal the policy to attackers, and old
// passwords may predate a policy change).
export const credentialsSchema = z.object({
  email: emailSchema,
  password: z.string().min(1).max(128),
});

export type SignupInput = z.infer<typeof signupSchema>;
export type CredentialsInput = z.infer<typeof credentialsSchema>;
