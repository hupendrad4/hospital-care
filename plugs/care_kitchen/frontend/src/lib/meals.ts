import type { Choice, Row, Status } from "@/types";

/** Marks a text for translation where `t` is not at hand. */
const label = (text: string) => text;

export const CHOICES: Record<Choice, string> = {
  vegetarian: label("Vegetarian"),
  non_vegetarian: label("Non-vegetarian"),
  egg: label("Vegetarian with egg"),
  jain: label("Jain"),
};
export const STATUSES: Record<Status, string> = {
  to_prepare: label("To prepare"),
  prepared: label("Prepared"),
  delivered: label("Delivered"),
  not_eaten: label("Not eaten"),
};
export const EXTRA_STATUSES = {
  ordered: label("Ordered"),
  delivered: label("Delivered"),
  cancelled: label("Cancelled"),
};

/** 13:00 is 1:00 PM. */
export function clock(time: string) {
  const [hour, minute] = time.split(":").map(Number);
  return `${hour % 12 || 12}:${String(minute).padStart(2, "0")} ${hour < 12 ? "AM" : "PM"}`;
}

export const rupees = (amount: string) =>
  new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(
    Number(amount),
  );

/** A tray belongs in its ward's list if there is, or should be, food on it. */
export const hasTray = (row: Row) =>
  row.state === "serve" || row.status !== "to_prepare";

/** The server sorts by ward, and puts patients without a ward last. */
export function byWard(rows: Row[]) {
  const wards = new Map<string, Row[]>();
  for (const row of rows.filter(hasTray))
    wards.set(row.ward, [...(wards.get(row.ward) ?? []), row]);
  return [...wards];
}

export const canPrepare = (row: Row) =>
  row.state === "serve" && row.status === "to_prepare";
export const canDeliver = (row: Row) =>
  row.state === "serve" && row.status === "prepared" &&
  !row.changes.length &&
  !row.wait_until;
/** Food that is made but must not go out as it is. */
export const isWrong = (row: Row) =>
  row.status === "prepared" && row.changes.length > 0;
/** Labels only for trays that will really go to a patient. */
export const needsLabel = (row: Row) =>
  row.state === "serve" &&
  (row.status === "to_prepare" || row.status === "prepared");

/** How many trays of each diet and food choice these rows need. */
export function totalsOf(rows: Row[]) {
  const totals = new Map<string, { diet: string; choice: Choice; count: number }>();
  for (const { state, diet, choice } of rows) {
    if (state !== "serve" || !choice) continue;
    const key = `${diet} ${choice}`;
    const count = (totals.get(key)?.count ?? 0) + 1;
    totals.set(key, { diet, choice, count });
  }
  return [...totals].sort(([a], [b]) => a.localeCompare(b)).map(([, total]) => total);
}

export const placeOf = (row: { ward: string; bed: string }) =>
  [row.ward, row.bed].filter(Boolean).join(", ");
