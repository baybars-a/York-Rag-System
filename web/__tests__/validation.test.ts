import { describe, it, expect } from "vitest";
import { signupSchema, credentialsSchema, emailSchema } from "@/lib/validation";

describe("input validation", () => {
  it("normalizes email (trim + lowercase)", () => {
    expect(emailSchema.parse("  Foo@Bar.COM ")).toBe("foo@bar.com");
  });

  it("rejects invalid emails", () => {
    expect(emailSchema.safeParse("not-an-email").success).toBe(false);
    expect(emailSchema.safeParse("a@b").success).toBe(false);
  });

  it("signup rejects short passwords", () => {
    const r = signupSchema.safeParse({ email: "a@b.com", password: "short" });
    expect(r.success).toBe(false);
  });

  it("signup rejects low-entropy passwords", () => {
    const r = signupSchema.safeParse({ email: "a@b.com", password: "aaaaaaaaaaaa" });
    expect(r.success).toBe(false);
  });

  it("signup rejects passwords lacking character-class diversity", () => {
    // Long and varied, but all lowercase — the distinct-character check alone
    // passed these.
    expect(
      signupSchema.safeParse({ email: "a@b.com", password: "correct-horse-battery" }).success,
    ).toBe(false);
    expect(
      signupSchema.safeParse({ email: "a@b.com", password: "CORRECT-HORSE-BATTERY-1" }).success,
    ).toBe(false);
  });

  it("signup accepts a strong password and optional name", () => {
    const r = signupSchema.safeParse({
      email: "Student@York.CA",
      password: "Correct-Horse-Battery-7",
      name: "Test Student",
    });
    expect(r.success).toBe(true);
    if (r.success) expect(r.data.email).toBe("student@york.ca");
  });

  it("credentials require presence but not the policy", () => {
    // An old/short password must still be submittable for sign-in.
    expect(credentialsSchema.safeParse({ email: "a@b.com", password: "x" }).success).toBe(true);
    expect(credentialsSchema.safeParse({ email: "a@b.com", password: "" }).success).toBe(false);
  });

  it("rejects over-length input (DoS guard)", () => {
    const huge = "a".repeat(200);
    expect(signupSchema.safeParse({ email: `${huge}@b.com`, password: "x".repeat(200) }).success).toBe(
      false,
    );
  });
});
