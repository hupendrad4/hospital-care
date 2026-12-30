/** Amounts arrive as decimal strings. Never pass them through a float. */

const rupees = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
});

export function formatMoney(value: string | null | undefined): string {
  if (value == null) return "-";
  // Intl accepts decimal strings and keeps every digit.
  return rupees.format(value as `${number}`);
}

const AMOUNT = /^\d{1,14}(\.\d{0,2})?$/;

export const isAmount = (value: string) => AMOUNT.test(value.trim());

/** Paise as a whole number, or null when the text is not an amount. */
export function toPaise(value: string): bigint | null {
  if (!isAmount(value)) return null;
  const [whole, fraction = ""] = value.trim().split(".");
  return BigInt(whole) * 100n + BigInt(fraction.padEnd(2, "0"));
}

export function fromPaise(paise: bigint): string {
  const size = paise < 0n ? -paise : paise;
  const text = `${size / 100n}.${String(size % 100n).padStart(2, "0")}`;
  return paise < 0n ? `-${text}` : text;
}

export function sumPaise(values: string[]): bigint {
  return values.reduce((sum, value) => sum + (toPaise(value) ?? 0n), 0n);
}
