export const PRICE_NEGOTIABLE_TEXT = "To be negotiated";

/**
 * Formats a price with two fractional digits (no grouping separators, so the
 * numeric value always appears verbatim). A null or undefined price yields
 * "To be negotiated".
 */
export function formatPrice(price: number | null | undefined): string {
  if (price === null || price === undefined || Number.isNaN(price)) {
    return PRICE_NEGOTIABLE_TEXT;
  }
  return price.toFixed(2);
}
