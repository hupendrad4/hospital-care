import {
  Ambulance,
  Ban,
  CalendarClock,
  CircleCheck,
  Wrench,
  type LucideIcon,
} from "lucide-react";

import type {
  BoardVehicle,
  FullTrip,
  Money,
  Paper,
  Papers,
  Status,
  Step,
  Trip,
  TripKind,
  Urgency,
  VehicleKind,
} from "@/types";

const label = (text: string) => text;

export const STEPS: Step[] = [
  "requested",
  "assigned",
  "left",
  "reached",
  "picked_up",
  "arrived",
  "finished",
];

export const STATUS: Record<Status, string> = {
  requested: label("Call taken"),
  assigned: label("Vehicle assigned"),
  left: label("On the way to the patient"),
  reached: label("With the patient"),
  picked_up: label("Patient on board"),
  arrived: label("Arrived"),
  finished: label("Finished"),
  cancelled: label("Cancelled"),
};

/** What the button for doing this step says. */
export const DO_STEP: Partial<Record<Status, string>> = {
  left: label("Vehicle has left"),
  reached: label("Reached the patient"),
  picked_up: label("Patient picked up"),
  arrived: label("Arrived at the drop place"),
  finished: label("Finish trip"),
};

export const EVENTS: Record<string, string> = {
  ...STATUS,
  left: label("Vehicle left"),
  reached: label("Reached patient"),
  picked_up: label("Picked up"),
  changed: label("Vehicle or crew changed"),
  corrected: label("Call details corrected"),
  undone: label("Step taken back"),
  back_by: label("Time back changed"),
  reading: label("Odometer corrected"),
  linked: label("Linked to a patient"),
  unlinked: label("Link to patient removed"),
  charged: label("Added to the bill"),
  uncharged: label("Taken off the bill"),
};

export const TRIP_KIND: Record<TripKind, string> = {
  to_hospital: label("Bring to hospital"),
  transfer: label("Transfer to another hospital"),
  home: label("Take home"),
};

export const URGENCY: Record<
  Urgency,
  { text: string; badge: "danger" | "orange" | "neutral"; edge: string }
> = {
  emergency: {
    text: label("Emergency"),
    badge: "danger",
    edge: "border-l-red-600",
  },
  urgent: { text: label("Urgent"), badge: "orange", edge: "border-l-orange-500" },
  routine: { text: label("Not urgent"), badge: "neutral", edge: "border-l-slate-400" },
};

export const VEHICLE_KIND: Record<VehicleKind, string> = {
  basic: label("Basic ambulance"),
  advanced: label("Advanced ambulance"),
  transport: label("Patient transport"),
  hearse: label("Hearse"),
  other: label("Other vehicle"),
};

export const PAPER: Record<Paper, string> = {
  insurance_until: label("Insurance"),
  fitness_until: label("Fitness certificate"),
  pollution_until: label("Pollution certificate"),
  service_due: label("Service"),
};
export const PAPERS = Object.keys(PAPER) as Paper[];

export const BILL: Record<NonNullable<Money["state"]>, string> = {
  on_bill: label("On the bill"),
  not_on_bill: label("Not on the bill yet"),
  to_collect: label("To collect"),
};

export type TileState = "available" | "assigned" | "out" | "servicing" | "out_of_use";

/** Every state has its own icon and words, so colour is never the only sign. */
export const TILE: Record<
  TileState,
  { text: string; icon: LucideIcon; tile: string; dot: string }
> = {
  available: {
    text: label("Available"),
    icon: CircleCheck,
    tile: "border-green-600 bg-green-50 text-green-900 dark:bg-green-950 dark:text-green-100",
    dot: "bg-green-600",
  },
  assigned: {
    text: label("Has a trip soon"),
    icon: CalendarClock,
    tile: "border-amber-300 bg-amber-100 text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-100",
    dot: "bg-amber-500",
  },
  out: {
    text: label("On a trip"),
    icon: Ambulance,
    tile: "border-sky-300 bg-sky-100 text-sky-900 dark:border-sky-700 dark:bg-sky-950 dark:text-sky-100",
    dot: "bg-sky-500",
  },
  servicing: {
    text: label("Being serviced"),
    icon: Wrench,
    tile: "border-slate-300 bg-slate-200 text-slate-700 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-200",
    dot: "bg-slate-500",
  },
  out_of_use: {
    text: label("Out of use"),
    icon: Ban,
    tile: "border-red-300 bg-red-100 text-red-900 dark:border-red-800 dark:bg-red-950 dark:text-red-100",
    dot: "bg-red-500",
  },
};
export const TILES = Object.keys(TILE) as TileState[];

const SOON = 60 * 60_000;

export function tileState(vehicle: BoardVehicle, now: string): TileState {
  if (vehicle.trip) return "out";
  if (vehicle.state !== "available") return vehicle.state;
  if (
    vehicle.next &&
    new Date(vehicle.next).getTime() - new Date(now).getTime() < SOON
  )
    return "assigned";
  return "available";
}

export const nextStep = (status: Status): Step | undefined =>
  status === "cancelled" ? undefined : STEPS[STEPS.indexOf(status) + 1];

export const isOut = (status: Status) =>
  ["left", "reached", "picked_up", "arrived"].includes(status);

export const isFull = (trip: Trip | FullTrip): trip is FullTrip => trip.full;

export const minutesBetween = (from: string, to: string) =>
  Math.max(0, Math.round((new Date(to).getTime() - new Date(from).getTime()) / 60_000));

/** Such as "45 min", "2 h 5 min" or "3 days". */
export function duration(minutes: number) {
  if (minutes < 60) return `${minutes} min`;
  if (minutes >= 2 * 24 * 60) return `${Math.floor(minutes / (24 * 60))} days`;
  const rest = minutes % 60;
  return `${Math.floor(minutes / 60)} h${rest ? ` ${rest} min` : ""}`;
}

export const allGood = (papers: Papers) =>
  !papers.expired.length && !papers.soon.length && !papers.missing.length;

export const money = (value: string | number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
    minimumFractionDigits: 0,
  }).format(Number(value));

/** The price in words, as the server will calculate it before tax. */
export function example(base: string, included: number, perKm: string, km: number) {
  return Number(base) + Math.max(0, km - included) * Number(perKm);
}

/** "2026-12-28T14:30" typed in the browser, as a moment. */
export const toMoment = (value: string) => new Date(value).toISOString();
export const addHours = (value: string | Date, hours: number) =>
  new Date(new Date(value).getTime() + hours * 3_600_000);
