import type { Summary } from "../types";
import { formatDay } from "./format";

export const money = (value: number, digits = 0) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: digits,
    minimumFractionDigits: 0,
  }).format(value);
/** Short enough for a chart's axis, in the lakh and crore people use here. */
export const short = (value: number) =>
  new Intl.NumberFormat("en-IN", {
    notation: value >= 10000 ? "compact" : "standard",
    maximumFractionDigits: 1,
  }).format(value);

const pad = (value: number) => String(value).padStart(2, "0");
/** `YYYY-MM-DD`, moved by whole days without any time zone taking part. */
export function shift(day: string, by: number) {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + by);
  return `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())}`;
}
const local = (day: string) => new Date(`${day}T00:00`);
const monthName = (day: string) =>
  new Intl.DateTimeFormat("en-IN", { month: "short", year: "numeric" }).format(
    local(day),
  );
const dayName = (day: string) =>
  new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short" }).format(
    local(day),
  );

export interface Point {
  label: string;
  title: string;
  values: number[];
}
/** One column a day, or a week or a month when there would be too many. */
export function points<T extends { date: string }>(
  days: T[],
  read: (day: T) => number[],
): Point[] {
  const monthly = days.length > 120;
  if (days.length <= 31)
    return days.map((day) => ({
      label: dayName(day.date),
      title: formatDay(local(day.date)),
      values: read(day),
    }));
  const groups: T[][] = [];
  for (const [index, day] of days.entries()) {
    const starts = monthly ? day.date.endsWith("-01") : index % 7 === 0;
    if (starts || index === 0) groups.push([]);
    groups.at(-1)!.push(day);
  }
  return groups.map((group) => {
    const first = group[0].date;
    const last = group.at(-1)!.date;
    return {
      label: monthly ? monthName(first) : dayName(first),
      title: `${dayName(first)} – ${dayName(last)}`,
      values: group
        .map(read)
        .reduce((sum, values) => sum.map((value, i) => value + values[i])),
    };
  });
}

/** Round numbers for the axis, ending at or above the largest value. */
export function ticks(largest: number) {
  if (largest <= 0) return [0, 1];
  const rough = largest / 4;
  const size = 10 ** Math.floor(Math.log10(rough));
  const step = Math.max(
    [1, 2, 5, 10].map((n) => n * size).find((n) => n >= rough) ?? 10 * size,
    1,
  );
  const count = Math.ceil(largest / step);
  return Array.from({ length: count + 1 }, (_, i) => i * step);
}

/** Opens correctly in Excel. */
export const toCsv = (rows: (string | number | null)[][]) =>
  rows
    .map((row) =>
      row
        .map((cell) => {
          const text = String(cell ?? "");
          return /[",\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
        })
        .join(","),
    )
    .join("\r\n");
export function download(name: string, text: string) {
  const url = URL.createObjectURL(
    new Blob(["\ufeff", text], { type: "text/csv;charset=utf-8" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}

const label = (text: string) => text;
/** The one thing to know first. Plain counts only: it never guesses a reason. */
export function headline(
  beds: Summary["beds"],
  collected?: number,
  visits = 0,
): { text: string; values: Record<string, string | number> } {
  if (!beds)
    return collected === undefined
      ? { text: label("{{number}} outpatient visits today"), values: { number: visits } }
      : { text: label("{{amount}} collected today"), values: { amount: money(collected) } };
  const full = beds.categories.filter((row) => row.total > 0 && row.free === 0);
  if (beds.total > 0 && beds.free === 0)
    return { text: label("No bed is free"), values: {} };
  if (full.length === 1 && full[0].name)
    return { text: label("No free bed in {{name}}"), values: { name: full[0].name } };
  if (full.length > 1)
    return {
      text: label("No free bed in {{number}} bed categories"),
      values: { number: full.length },
    };
  const values = { free: beds.free, total: beds.total };
  return beds.free * 10 <= beds.total
    ? { text: label("Only {{free}} of {{total}} beds are free"), values }
    : { text: label("{{free}} of {{total}} beds are free"), values };
}
