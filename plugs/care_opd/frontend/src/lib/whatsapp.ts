/** A chat with this number and the text typed in, or null when it is not a usable number. */
export function whatsAppLink(phone: string | null | undefined, text: string) {
  const digits = (phone ?? "").replace(/\D/g, "");
  const number = digits.length === 10 ? `91${digits}` : digits;
  return number.length < 11 || number.length > 15
    ? null
    : `https://wa.me/${number}?text=${encodeURIComponent(text)}`;
}
