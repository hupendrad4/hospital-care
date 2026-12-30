import type { Blood, Choice, Count, Issue, Unit } from "@/types";

const label = (text: string) => text;

export const GROUPS = ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"];
/** A real minus sign and a space are easier to tell from a plus at a glance. */
export const showGroup = (group: string) =>
  group.replace("-", " −").replace("+", " +");

export const COMPONENTS: Record<string, string> = {
  whole_blood: label("Whole blood"),
  red_cells: label("Red cells"),
  plasma: label("Plasma (FFP)"),
  platelets: label("Platelets"),
  cryo: label("Cryoprecipitate"),
};
export const STATUS: Record<
  string,
  { name: string; variant: "warning" | "green" | "info" | "neutral" | "danger" }
> = {
  quarantine: { name: label("Do not use yet"), variant: "warning" },
  available: { name: label("Ready"), variant: "green" },
  reserved: { name: label("Kept for a patient"), variant: "info" },
  issued: { name: label("Given out"), variant: "info" },
  transfused: { name: label("Used"), variant: "neutral" },
  returned: { name: label("Came back, discard it"), variant: "warning" },
  discarded: { name: label("Discarded"), variant: "neutral" },
};
const EXPIRED = { name: label("Expired"), variant: "danger" } as const;
const STOP = { name: label("Do not use"), variant: "danger" } as const;

/** What to call a bag. Expired and unsafe come before anything else. */
export function unitStatus(unit: Pick<Unit, "status" | "expired"> & { stopped?: boolean }) {
  const inStock = ["quarantine", "available", "reserved"].includes(unit.status);
  if (unit.stopped && inStock) return STOP;
  if (unit.expired && inStock) return EXPIRED;
  return STATUS[unit.status];
}

export const URGENCY: Record<
  string,
  { name: string; variant: "neutral" | "warning" | "danger" }
> = {
  routine: { name: label("Routine"), variant: "neutral" },
  urgent: { name: label("Urgent"), variant: "warning" },
  emergency: { name: label("Life in danger"), variant: "danger" },
};
export const REACTIONS: Record<string, string> = {
  febrile: label("Fever or chills"),
  allergic: label("Allergy: rash or itching"),
  anaphylaxis: label("Severe allergy (anaphylaxis)"),
  acute_haemolytic: label("Red cells breaking down (acute haemolytic)"),
  delayed_haemolytic: label("Red cells breaking down, days later"),
  trali: label("Lung injury (TRALI)"),
  taco: label("Too much fluid (TACO)"),
  septic: label("Infection from the bag"),
  hypotensive: label("Low blood pressure"),
  other: label("Other or not known yet"),
};
export const EVENTS: Record<string, string> = {
  received: label("Received"),
  tested: label("Test results saved"),
  corrected: label("Group corrected"),
  confirmed: label("Tests and group confirmed"),
  released: label("Ready to use"),
  stopped: label("Stopped"),
  moved: label("Moved to"),
  matched: label("Cross-match"),
  reserved: label("Kept for a patient"),
  unreserved: label("No longer kept"),
  issued: label("Given out"),
  started: label("Transfusion started"),
  ended: label("Transfusion ended"),
  reaction: label("Reaction"),
  returned: label("Came back"),
  discarded: label("Discarded"),
};

export const countOf = (rows: Count[], component: string, group: string) =>
  rows.find((row) => row.component === component && row.group === group)?.count ?? 0;

/** What a doctor may accept in an emergency. The server decides the details. */
const ACCEPTABLE = ["group_unknown", "crossmatch_missing", "rh", "platelet_group"];
/** With an unknown group only these are offered (rules in the server's compat.py). */
const FOR_ANYONE: Record<string, string[]> = {
  red_cells: ["O-", "O+"],
  plasma: ["AB-", "AB+"],
  platelets: GROUPS,
};
/** What can be done with a bag for one request. The server checks it all again. */
export function choiceSteps(
  choice: Pick<Choice, "kept" | "stops" | "component" | "group">,
) {
  const codes = choice.stops.map((stop) => stop.code);
  const onlyMatchMissing = codes.every((code) => code === "crossmatch_missing");
  return {
    match: !codes.some((code) => ["abo", "rh", "crossmatch_bad", "expired"].includes(code)),
    keep: !choice.kept && onlyMatchMissing,
    give: choice.kept && !codes.length,
    emergency:
      codes.length > 0 &&
      codes.every((code) => ACCEPTABLE.includes(code)) &&
      (!codes.includes("group_unknown") ||
        Boolean(FOR_ANYONE[choice.component]?.includes(choice.group))),
    fits: onlyMatchMissing,
  };
}

/** Two different people must have checked in the last half hour, one of them me. */
export function mayStart(checks: Issue["checks"]) {
  const fresh = checks.filter((check) => check.fresh);
  return fresh.some((check) => check.mine) && fresh.some((check) => !check.mine);
}

export const usableSamples = (blood: Blood, hours: number, now = Date.now()) =>
  blood.samples.filter(
    (sample) => Date.parse(sample.collected_at) + hours * 3_600_000 > now,
  );

/** A bag number as the server keeps it, so typing and scanning compare equal. */
export const tidyNumber = (text: string) => text.replace(/\s+/g, "").toUpperCase();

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
