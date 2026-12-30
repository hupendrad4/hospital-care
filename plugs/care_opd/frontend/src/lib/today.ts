import type { Doctor, Patient, State } from "../types";

export const LISTS: State[] = ["with_doctor", "waiting", "expected", "done"];

/** Who did not come is shown with those who are done: nothing more to do. */
export const listOf = (state: State): State => (state === "missed" ? "done" : state);

export function split(patients: Patient[], doctor: string) {
  const lists: Record<string, Patient[]> = Object.fromEntries(
    LISTS.map((name) => [name, []]),
  );
  for (const patient of patients)
    if (!doctor || patient.doctor === doctor)
      lists[listOf(patient.state)].push(patient);
  return lists;
}

/** Doctors with patients today first; the rest still take walk-in patients. */
export function busyFirst(doctors: Doctor[], patients: Patient[]) {
  return doctors
    .map((doctor) => ({
      ...doctor,
      waiting: patients.filter((p) => p.doctor === doctor.id && p.state === "waiting")
        .length,
      busy: patients.some((p) => p.doctor === doctor.id),
    }))
    .sort((a, b) => Number(b.busy) - Number(a.busy));
}

/** A ten digit number is an Indian mobile; anything else needs its + code. */
export function phoneOf(typed: string) {
  const text = typed.replace(/[\s()-]/g, "");
  if (/^\+\d{8,15}$/.test(text)) return text;
  const digits = text.replace(/^(0|91)(?=\d{10}$)/, "");
  return /^[6-9]\d{9}$/.test(digits) ? `+91${digits}` : null;
}
