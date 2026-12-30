import {
  Ban,
  BedDouble,
  CalendarClock,
  Sparkles,
  UserRound,
  type LucideIcon,
} from "lucide-react";

import { dayWindow } from "@/lib/format";
import type { Bed, BedState, Category } from "@/types";

const label = (text: string) => text;

/** Every state has its own icon and words, so colour is never the only sign. */
export const STATE: Record<
  BedState,
  { text: string; icon: LucideIcon; tile: string; dot: string }
> = {
  free: {
    text: label("Free"),
    icon: BedDouble,
    tile: "border-green-600 bg-green-50 text-green-900 dark:bg-green-950 dark:text-green-100",
    dot: "bg-green-600",
  },
  occupied: {
    text: label("Occupied"),
    icon: UserRound,
    tile: "border-slate-300 bg-slate-200 text-slate-700 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-200",
    dot: "bg-slate-500",
  },
  reserved: {
    text: label("Booked"),
    icon: CalendarClock,
    tile: "border-amber-300 bg-amber-100 text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100",
    dot: "bg-amber-500",
  },
  cleaning: {
    text: label("Cleaning"),
    icon: Sparkles,
    tile: "border-sky-300 bg-sky-100 text-sky-900 dark:border-sky-700 dark:bg-sky-950 dark:text-sky-100",
    dot: "bg-sky-500",
  },
  out_of_use: {
    text: label("Out of use"),
    icon: Ban,
    tile: "border-red-300 bg-red-100 text-red-900 dark:border-red-800 dark:bg-red-950 dark:text-red-100",
    dot: "bg-red-500",
  },
};
export const STATES = Object.keys(STATE) as BedState[];

export const COLORS: Record<string, string> = {
  slate: "border-t-slate-500",
  green: "border-t-green-600",
  blue: "border-t-blue-600",
  purple: "border-t-purple-600",
  amber: "border-t-amber-500",
  rose: "border-t-rose-600",
  teal: "border-t-teal-600",
};

export function count(beds: Bed[]) {
  const result = Object.fromEntries(STATES.map((s) => [s, 0])) as Record<
    BedState,
    number
  >;
  for (const bed of beds) result[bed.state] += 1;
  return result;
}

export function byWard(beds: Bed[]) {
  const wards = new Map<string, { id: string; name: string; beds: Bed[] }>();
  for (const bed of beds) {
    const { id, name } = bed.ward ?? { id: "", name: "" };
    if (!wards.has(id)) wards.set(id, { id, name, beds: [] });
    wards.get(id)!.beds.push(bed);
  }
  return [...wards.values()]
    .map((ward) => ({
      ...ward,
      beds: ward.beds.sort((a, b) =>
        a.name.localeCompare(b.name, "en", { numeric: true }),
      ),
    }))
    .sort((a, b) => a.name.localeCompare(b.name));
}

export const money = (value: string | number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
    minimumFractionDigits: 0,
  }).format(Number(value));

/** Calendar nights, at least one: the same rule the server charges by. */
export function nights(from: string, to: string) {
  const [a, b] = [dayWindow(from).start, dayWindow(to).start];
  return Math.max(1, Math.round((b.getTime() - a.getTime()) / 86_400_000));
}

/** One booking ends and the next begins in the morning, never during a night. */
export const CHANGEOVER_HOUR = 10;

/** From now if it starts today, or else from the changeover hour. */
export function period(from: string, to: string, now = new Date()) {
  const at = (day: string) => {
    const { start } = dayWindow(day);
    start.setHours(CHANGEOVER_HOUR);
    return start;
  };
  const start = dayWindow(from).start <= now ? now : at(from);
  return { start: start.toISOString(), end: at(to).toISOString() };
}

export const categoryOf = (bed: Bed, categories: Category[]) =>
  categories.find((c) => c.id === bed.category);

const WOMEN = /(^|[^a-z])(female|females|women|women's|ladies|lady|maternity)([^a-z]|$)|महिला|स्त्री|प्रसूति|प्रसूती/i;
const MEN = /(^|[^a-z])(male|males|men|men's|gents|gentlemen)([^a-z]|$)|पुरुष/i;

/** Whom a ward is for, read from its name. Null when the name does not say, or names both. */
export function wardFor(name?: string | null): "female" | "male" | null {
  const women = WOMEN.test(name ?? "");
  const men = MEN.test(name ?? "");
  return women === men ? null : women ? "female" : "male";
}

/** Only for a man in a women's ward or the reverse. Others are left to the staff. */
export function isWrongWard(ward?: string | null, gender?: string | null) {
  const only = wardFor(ward);
  return (
    only !== null && (gender === "male" || gender === "female") && gender !== only
  );
}
