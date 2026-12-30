import { formatDate, formatDay } from "./format";

/** Paise only when there are some. */
export const money = (value: number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: Number.isInteger(Math.round(value * 100) / 100) ? 0 : 2,
    maximumFractionDigits: 2,
  }).format(value);
/** A day of the books, as text. It is never moved by a time zone. */
export const day = (value: string) => formatDate(`${value}T00:00`);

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

/** The server writes the file; the mark makes Excel read it as UTF-8. */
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

/** First and last day of a month, ending today in the current one. */
export function monthDates(month: string, today: string) {
  const [year, number] = month.split("-").map(Number);
  const next = number === 12 ? `${year + 1}-01-01` : `${year}-${pad(number + 1)}-01`;
  const last = shift(next, -1);
  return { first: `${month}-01`, last: last > today ? today : last };
}
export const monthTitle = (month: string) =>
  new Intl.DateTimeFormat("en-IN", { month: "long", year: "numeric" }).format(
    local(`${month}-01`),
  );
/** The last months, newest first, for a list to choose from. */
export function recentMonths(today: string, count = 24) {
  let [year, month] = today.split("-").map(Number);
  return Array.from({ length: count }, () => {
    const name = `${year}-${pad(month)}`;
    month -= 1;
    if (!month) [year, month] = [year - 1, 12];
    return name;
  });
}

export const NOTES = ["500", "200", "100", "50", "20", "10", "5", "2", "1"];
/** In paise inside, so 0.1 + 0.2 is 0.3. */
export const sumNotes = (notes: Record<string, string>, other: string) =>
  (NOTES.reduce((sum, note) => sum + Number(note) * Number(notes[note] || 0), 0) *
    100 +
    Math.round(Number(other || 0) * 100)) /
  100;
export const minus = (a: number, b: number) =>
  (Math.round(a * 100) - Math.round(b * 100)) / 100;
