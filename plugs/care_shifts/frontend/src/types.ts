export interface Config {
  permissions: Record<"view" | "manage" | "decide" | "own", boolean>;
  today: string;
  user: string;
}
export interface Person {
  id: string;
  name: string;
  username: string;
}
export interface Staff extends Person {
  jobs: string[];
  departments: string[];
}
export interface Place {
  id: string;
  name: string;
}
export interface ShiftType {
  id: string;
  name: string;
  /** HH:MM. An end not after the start is on the next day. */
  start_time: string;
  end_time: string;
  color: string;
}
export interface Duty {
  id: string;
  day: string;
  start: string;
  end: string;
  /** The shift type's id. */
  shift: string;
  name: string;
  color: string;
  location: Place | null;
  published: boolean;
}
export type StaffDuty = Duty & { user: Person };
export interface Need {
  location: string;
  shift: string;
  minimum: number;
}
export interface Week {
  start: string;
  today: string;
  staff: Staff[];
  types: ShiftType[];
  places: Place[];
  duties: StaffDuty[];
  leave: {
    user: string;
    first: string;
    last: string;
    status: "requested" | "approved";
  }[];
  /** Only for people who plan the roster. */
  needs?: Need[];
}
export interface Room {
  location: Place | null;
  now: StaffDuty[];
  next: StaffDuty[];
  needs: { name: string; minimum: number; planned: number }[];
}
export type LeaveStatus = "requested" | "approved" | "refused" | "cancelled";
export interface Leave {
  id: string;
  user: Person;
  first: string;
  last: string;
  kind: string;
  reason: string;
  status: LeaveStatus;
  decided_by: string | null;
  decision_note: string;
}
export interface Waiting extends Leave {
  own: boolean;
  duties: Duty[];
  appointments: number;
}
export interface Placed {
  added: number;
  skipped: { name: string; day: string; shift: string; why: "leave" | "busy" }[];
  short_rest: { name: string; day: string; shift: string }[];
}
