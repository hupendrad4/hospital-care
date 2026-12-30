import type { Duty, Need, ShiftType, StaffDuty } from "@/types";
import { shiftDay } from "@/lib/format";

export const weekDays = (start: string) =>
  Array.from({ length: 7 }, (_, i) => shiftDay(start, i));

const label = (text: string) => text;
export const COLORS: Record<string, { name: string; className: string }> = {
  amber: {
    name: label("Yellow"),
    className:
      "border-amber-300 bg-amber-100 text-amber-950 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100",
  },
  blue: {
    name: label("Blue"),
    className:
      "border-blue-300 bg-blue-100 text-blue-950 dark:border-blue-700 dark:bg-blue-950 dark:text-blue-100",
  },
  violet: {
    name: label("Purple"),
    className:
      "border-violet-300 bg-violet-100 text-violet-950 dark:border-violet-700 dark:bg-violet-950 dark:text-violet-100",
  },
  green: {
    name: label("Green"),
    className:
      "border-green-300 bg-green-100 text-green-950 dark:border-green-700 dark:bg-green-950 dark:text-green-100",
  },
  rose: {
    name: label("Pink"),
    className:
      "border-rose-300 bg-rose-100 text-rose-950 dark:border-rose-700 dark:bg-rose-950 dark:text-rose-100",
  },
  slate: {
    name: label("Grey"),
    className:
      "border-slate-300 bg-slate-100 text-slate-950 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100",
  },
};
export const colorOf = (color: string) =>
  (COLORS[color] ?? COLORS.slate).className;

export const KINDS: Record<string, string> = {
  casual: label("Casual leave"),
  sick: label("Sick leave"),
  earned: label("Earned leave"),
  maternity: label("Maternity leave"),
  unpaid: label("Unpaid leave"),
  other: label("Other"),
};

export const hours = (duties: Pick<Duty, "start" | "end">[]) =>
  Math.round(
    duties.reduce(
      (sum, duty) => sum + (Date.parse(duty.end) - Date.parse(duty.start)),
      0,
    ) / 360_000,
  ) / 10;

/** Wards and shifts with fewer people than they need on a day. */
export function gaps(day: string, needs: Need[], duties: StaffDuty[]) {
  return needs
    .map((need) => ({
      ...need,
      planned: duties.filter(
        (duty) =>
          duty.day === day &&
          duty.shift === need.shift &&
          duty.location?.id === need.location,
      ).length,
    }))
    .filter((need) => need.planned < need.minimum);
}

/** 14:00 as 2 PM, 21:30 as 9:30 PM. */
export function clock(time: string) {
  const [hour, minute] = time.split(":").map(Number);
  return `${hour % 12 || 12}${minute ? `:${String(minute).padStart(2, "0")}` : ""} ${hour < 12 ? "AM" : "PM"}`;
}
export const span = (type: Pick<ShiftType, "start_time" | "end_time">) =>
  `${clock(type.start_time)} – ${clock(type.end_time)}`;
