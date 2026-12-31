/** ₹550, or ₹550.50 when there are paise. */
export function rupees(amount: string | number) {
  const value = Number(amount);
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: Number.isInteger(value) ? 0 : 2,
    maximumFractionDigits: 2,
  }).format(value);
}

/** What every UPI app understands. The amount is filled in and no patient is named. */
export function upiLink(
  to: { id: string; name: string },
  amount: string | number,
  note: string,
) {
  const fields = { pn: to.name, am: Number(amount).toFixed(2), cu: "INR", tn: note };
  return `upi://pay?pa=${to.id}&${Object.entries(fields)
    .map(([key, value]) => `${key}=${encodeURIComponent(value)}`)
    .join("&")}`;
}
