import { describe, it, expect } from "vitest";
import { hashPassword, verifyPassword, DUMMY_HASH } from "@/lib/password";

describe("password hashing (Argon2id)", () => {
  it("produces an argon2id PHC string", async () => {
    const h = await hashPassword("correct horse battery staple");
    expect(h.startsWith("$argon2id$")).toBe(true);
  });

  it("salts — same password hashes differently each time", async () => {
    const a = await hashPassword("same-password-123");
    const b = await hashPassword("same-password-123");
    expect(a).not.toBe(b);
  });

  it("verifies the correct password and rejects the wrong one", async () => {
    const h = await hashPassword("s3cure-passphrase!!");
    expect(await verifyPassword(h, "s3cure-passphrase!!")).toBe(true);
    expect(await verifyPassword(h, "wrong-passphrase")).toBe(false);
  });

  it("DUMMY_HASH is a valid hash that verifies false without throwing (timing guard)", async () => {
    // Must not throw — a throw would return near-instantly and reopen the
    // enumeration timing channel.
    await expect(verifyPassword(DUMMY_HASH, "anything")).resolves.toBe(false);
    expect(DUMMY_HASH.startsWith("$argon2id$")).toBe(true);
  });

  it("verifyPassword returns false (not throws) on a malformed hash", async () => {
    await expect(verifyPassword("not-a-hash", "x")).resolves.toBe(false);
  });
});
