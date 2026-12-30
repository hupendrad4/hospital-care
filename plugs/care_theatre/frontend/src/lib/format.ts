import type { User } from "@/types";

const pad = (value: number) => String(value).padStart(2, "0");
const format = (value: string | Date, options: Intl.DateTimeFormatOptions) =>
  new Intl.DateTimeFormat("en-IN", options).format(new Date(value));

/** Month names, never bare numbers: 11/12 is two different days. */
export const formatDate = (value: string | Date) =>
  format(value, { day: "numeric", month: "short", year: "numeric" });
export const formatDay = (value: string | Date) =>
  format(value, { weekday: "short", day: "numeric", month: "short" });
export const formatTime = (value: string | Date) =>
  format(value, { hour: "numeric", minute: "2-digit", hour12: true })
    .toUpperCase();
export const formatDateTime = (value: string | Date) =>
  `${formatDate(value)}, ${formatTime(value)}`;

export const userName = (user: User | null | undefined) =>
  user
    ? [user.prefix, user.first_name, user.last_name, user.suffix]
        .filter(Boolean)
        .join(" ") || user.username
    : "";

/** `YYYY-MM-DD` for a date input, in the user's own time zone. */
export const toDateInput = (date: Date) =>
  `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
export const toDateTimeInput = (value: string | Date) => {
  const date = new Date(value);
  return `${toDateInput(date)}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
};

/** Local midnight to the next local midnight, so 23 and 25 hour days are right. */
export function dayWindow(day: string) {
  const [year, month, date] = day.split("-").map(Number);
  return {
    start: new Date(year, month - 1, date),
    end: new Date(year, month - 1, date + 1),
  };
}
export function shiftDay(day: string, by: number) {
  const { start } = dayWindow(day);
  start.setDate(start.getDate() + by);
  return toDateInput(start);
}

export const money = (value: string | number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
    minimumFractionDigits: 0,
  }).format(Number(value));
