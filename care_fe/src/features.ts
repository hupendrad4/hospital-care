import { useSyncExternalStore } from "react";

/**
 * The parts of the app this hospital does not have (see the care_features add-on).
 * The server closes those parts; here their menus and buttons are left out.
 *
 * The last answer is kept in the browser, so it is known before the first page is
 * drawn and without a connection. Nothing kept and no answer: everything is shown.
 *
 * Imported by care.config.ts, so it must not import from the app.
 */
const KEY = "features_off";

function kept(): readonly string[] {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(value) ? value.map(String) : [];
  } catch {
    return [];
  }
}

let off = kept();
const listeners = new Set<() => void>();
/** care.config.ts fixes the kinds of visit when it loads. */
const admissionAtStart = !off.includes("beds");

export const isOff = (part: string) => off.includes(part);

/** Asks the server. Returns true when the page must load again to follow it. */
/** Beds are in use, or this patient is still in one from before they were switched off. */
export const bedsMatter = (visit: {
  encounter_class: string;
  current_location?: unknown;
}) =>
  !isOff("beds") ||
  ["imp", "obsenc"].includes(visit.encounter_class) ||
  !!visit.current_location;

export async function refreshFeatures(apiUrl: string): Promise<boolean> {
  try {
    const answer = await fetch(`${apiUrl}/api/care_features/state/`, {
      signal: AbortSignal.timeout(5000),
      credentials: "omit",
      cache: "no-store",
    });
    // Without the add-on there is nothing to switch.
    const next: unknown =
      answer.status === 404 ? [] : answer.ok ? (await answer.json()).off : null;
    if (!Array.isArray(next)) return false;
    const list = next.map(String);
    if (list.join() !== off.join()) {
      off = list;
      localStorage.setItem(KEY, JSON.stringify(list));
      listeners.forEach((tell) => tell());
    }
    return !isOff("beds") !== admissionAtStart && kept().join() === off.join();
  } catch {
    return false;
  }
}

/** Follows changes the provider makes while the app is open. */
export function watchFeatures(apiUrl: string) {
  const check = () => {
    if (!document.hidden) void refreshFeatures(apiUrl);
  };
  setInterval(check, 60_000);
  document.addEventListener("visibilitychange", check);
}

function subscribe(tell: () => void) {
  listeners.add(tell);
  return () => {
    listeners.delete(tell);
  };
}

/** The switched-off parts; the component is drawn again when they change. */
export const useOffParts = () => useSyncExternalStore(subscribe, () => off);

/** `useIsOff()("beds")` */
export function useIsOff() {
  const parts = useOffParts();
  return (part: string) => parts.includes(part);
}

/** The part an add-on is: "care_beds_fe" → "beds". */
export const partOfAddon = (slug: string) =>
  /^care_([a-z]+?)(_fe)?$/.exec(slug)?.[1] ?? "";

const PAGES: [RegExp, string][] = [
  [
    /^\/facility\/[^/]+\/(opd|reports|books|beds|insurance|theatre|payroll|kitchen|ambulance)(\/|$)/i,
    "",
  ],
  [/^\/facility\/[^/]+\/duty(\/|$)/i, "shifts"],
  [/^\/facility\/[^/]+\/blood-bank(\/|$)/i, "bloodbank"],
  [
    /^\/facility\/[^/]+\/(bed-availability|encounters\/locations|patients\/admission|locations\/[^/]+\/beds)(\/|$)/i,
    "beds",
  ],
  [
    /^\/facility\/[^/]+\/locations\/[^/]+\/(medication_|inventory)/i,
    "pharmacy",
  ],
  [/^\/facility\/[^/]+\/locations\/[^/]+\/service_requests(\/|$)/i, "lab"],
  [/^\/patient\/bills\/./i, "books"],
];

/** The switched-off part that a page belongs to. */
export function offPartOfPage(path: string): string | undefined {
  if (/^\/patient\/bills\/?$/i.test(path)) {
    return isOff("books") && isOff("insurance") ? "books" : undefined;
  }
  for (const [pattern, part] of PAGES) {
    const match = pattern.exec(path);
    if (!match) continue;
    const key = part || match[1].toLowerCase();
    if (isOff(key)) return key;
  }
  return undefined;
}
