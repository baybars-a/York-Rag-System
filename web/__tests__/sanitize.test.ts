import { describe, it, expect } from "vitest";
import { sanitizeTitle } from "@/lib/conversations";

// Conversation titles are user-supplied (the first message) and are rendered in
// the history drawer and any future export path. Strip markup-significant
// characters at the storage boundary rather than trusting every render site.
describe("conversation title sanitization", () => {
  it("strips markup-significant characters", () => {
    expect(sanitizeTitle("<script>alert(1)</script>")).toBe("scriptalert(1)/script");
    // Stripping leaves gaps, which the whitespace pass then collapses.
    expect(sanitizeTitle('a "quoted" & \'escaped\' title')).toBe("a quoted escaped title");
  });

  it("caps length so a 1000-char query can't become a 1000-char title", () => {
    expect(sanitizeTitle("a".repeat(500))).toHaveLength(80);
  });

  it("collapses whitespace", () => {
    expect(sanitizeTitle("what   is\n\nthe\tpolicy")).toBe("what is the policy");
  });

  it("falls back rather than storing an empty title", () => {
    expect(sanitizeTitle("<>&\"'")).toBe("New conversation");
    expect(sanitizeTitle("   ")).toBe("New conversation");
  });

  it("leaves ordinary questions intact", () => {
    const q = "How do I request an academic accommodation?";
    expect(sanitizeTitle(q)).toBe(q);
  });
});
