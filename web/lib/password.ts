import { hash, verify } from "@node-rs/argon2";

// OWASP-recommended Argon2id parameters (memory in KiB).
const OPTS = { memoryCost: 19456, timeCost: 2, parallelism: 1 } as const;

export function hashPassword(password: string): Promise<string> {
  return hash(password, OPTS);
}

/** Timing-safe verify (argon2 verify is constant-time); never throws. */
export async function verifyPassword(phc: string, password: string): Promise<boolean> {
  try {
    return await verify(phc, password);
  } catch {
    return false;
  }
}

// A valid Argon2id hash of a random string. When a login targets a non-existent
// account we still verify against this so response timing is indistinguishable
// from the wrong-password case — closing the account-enumeration timing channel.
export const DUMMY_HASH =
  "$argon2id$v=19$m=19456,t=2,p=1$5/Bt69EtFgLyWOpvr90oyw$DmEYwRQ3X26cb1g1Hmtgq7QEUqGYgSd9ybxlBdCsCPg";
