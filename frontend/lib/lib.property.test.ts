import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { PRICE_NEGOTIABLE_TEXT, formatPrice } from "./price";
import { buildWhatsappLink } from "./whatsapp";

const RUNS = { numRuns: 100 };

describe("Feature: model-listing-site, Property 1: WhatsApp link construction", () => {
  // **Validates: Requirements 1.4, 3.3, 4.2**
  it("returns https://wa.me/ followed by only the digits of the number", () => {
    const phone = fc
      .string({ unit: "grapheme-ascii", maxLength: 30 })
      .filter((s) => /\d/.test(s));
    fc.assert(
      fc.property(phone, (number) => {
        const link = buildWhatsappLink(number);
        const digits = number.replace(/\D/g, "");
        expect(link.startsWith("https://wa.me/")).toBe(true);
        expect(link.slice("https://wa.me/".length)).toBe(digits);
        expect(link).toMatch(/^https:\/\/wa\.me\/\d+$/);
      }),
      RUNS,
    );
  });

  it("builds the link from a typical formatted number", () => {
    expect(buildWhatsappLink("+1 (555) 123-4567")).toBe("https://wa.me/15551234567");
  });
});

describe("Feature: model-listing-site, Property 2: Price formatting", () => {
  // **Validates: Requirements 3.4, 3.5**
  it("contains the numeric value of any non-negative decimal price", () => {
    // Prices with at most two decimals, built from integer cents.
    const price = fc.integer({ min: 0, max: 100_000_000 }).map((cents) => cents / 100);
    fc.assert(
      fc.property(price, (p) => {
        const text = formatPrice(p);
        expect(text).toContain(String(p));
        expect(Number(text)).toBe(p);
      }),
      RUNS,
    );
  });

  it("returns exactly 'To be negotiated' for a null price", () => {
    expect(formatPrice(null)).toBe("To be negotiated");
    expect(PRICE_NEGOTIABLE_TEXT).toBe("To be negotiated");
  });
});
