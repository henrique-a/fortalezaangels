/**
 * Builds a WhatsApp click-to-chat link from a phone number.
 * Only the digits of the number are kept: https://wa.me/<digits>.
 */
export function buildWhatsappLink(number: string): string {
  const digits = number.replace(/\D/g, "");
  return `https://wa.me/${digits}`;
}
