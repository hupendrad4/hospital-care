export type Can = "view" | "manage" | "confirm" | "request" | "give" | "setup";
export interface Config {
  permissions: Record<Can, boolean>;
  today: string;
  now: string;
  user: string;
  /** Every test a donation needs here: key and name. */
  tests: Record<string, string>;
  /** Whether this hospital collects blood itself. */
  collects: boolean;
  strict_platelets: boolean;
  crossmatch_hours: number;
  return_minutes: number;
}
export type Status =
  | "quarantine"
  | "available"
  | "reserved"
  | "issued"
  | "transfused"
  | "returned"
  | "discarded";
export interface Unit {
  id: string;
  bag_number: string;
  component: string;
  group: string;
  volume_ml: number;
  expires_at: string;
  storage: string;
  status: Status;
  expired: boolean;
  usable: boolean;
  /** Only told to those who work in the blood bank. */
  reactive?: boolean;
}
export interface Count {
  component: string;
  group: string;
  count: number;
}
export interface Stock {
  now: string;
  expiring_days: number;
  free: Count[];
  kept: Count[];
  low: (Count & { least: number })[];
  expiring: Unit[];
  expired: number;
  waiting: number;
  /** Only told to those who work in the blood bank. */
  reactive?: number;
}
export interface Person {
  id: string;
  name: string;
}
export interface People {
  doctors: Person[];
  staff: Person[];
}
export interface Patient extends Person {
  year_of_birth: number | null;
  gender: string;
}
interface Result {
  id: string;
  tested_by: string;
  tested_by_id: string;
  tested_at: string;
  void_reason: string;
  voided_by: string | null;
}
export interface GroupTest extends Result {
  group: string;
  accepted_by: string | null;
  accept_reason: string;
}
export interface Match extends Result {
  bag_number: string;
  sample: string;
  compatible: boolean;
  method: string;
  valid_until: string;
  too_old: boolean;
}
export interface Sample {
  id: string;
  number: string;
  collected_at: string;
  collected_by: string;
  tests: GroupTest[];
  matches: Match[];
}
export interface Blood {
  state: "none" | "one" | "conflict" | "confirmed";
  group: string | null;
  registered: string | null;
  warnings: string[];
  samples: Sample[];
}
export interface BloodRequest {
  id: string;
  patient: Patient;
  encounter: string;
  place: string;
  component: string;
  units: number;
  urgency: string;
  needed_by: string;
  reason: string;
  consent: boolean;
  consent_note: string;
  doctor: string;
  requested_by: string;
  requested_at: string;
  given: number;
  kept: number;
  status: "open" | "done" | "cancelled";
  cancel_reason: string;
}
export interface Issue {
  id: string;
  unit: Omit<Unit, "usable">;
  request: string;
  patient: Patient;
  encounter: string;
  issued_at: string;
  issued_by: string;
  taken_by: string;
  warnings: string[];
  emergency: false | { reason: string; doctor: string; accepted: string[] };
  needs_match: boolean;
  /** Reasons to stop now. */
  problems: string[];
  checks: { name: string; at: string; mine: boolean; fresh: boolean }[];
  started_at: string | null;
  started_by: string | null;
  ended_at: string | null;
  ended_by: string | null;
  given_ml: number | null;
  returned_at: string | null;
  returned_by: string | null;
  return_note: string;
  reactions: {
    kind: string;
    noticed_at: string;
    action_taken: string;
    stopped: boolean;
    reported_by: string;
  }[];
  charge_problem: string;
}
export interface Choice extends Unit {
  kept: boolean;
  /** Why this bag may not be given out as it is. */
  stops: { code: string; text: string }[];
  warnings: string[];
  matched_until: string | null;
  needs_match: boolean;
}
export interface RequestPage extends BloodRequest {
  blood: Blood;
  choices: Choice[];
  issues: Issue[];
}
export interface Visit {
  blood: Blood;
  requests: BloodRequest[];
  issues: Issue[];
}
export interface Donation {
  id: string;
  number: string;
  source: "centre" | "own";
  source_name: string;
  licence: string;
  reference: string;
  collected_at: string;
  group: string;
  reactive: boolean;
  entered_by: string;
  released_at: string | null;
  released_by: string | null;
  handled_by_you: boolean;
  tests: {
    test: string;
    name: string;
    reactive: boolean;
    from_label: boolean;
    method: string;
    tested_by: string;
    tested_at: string;
  }[];
  missing: string[];
  donor: string | null;
}
/** People who only see the stock get no more than `Unit`. */
export interface UnitPage extends Unit {
  donation?: Donation;
  siblings?: Unit[];
  discard_reason?: string;
  reserved_for?: { id: string; patient: string } | null;
  events?: {
    action: string;
    note: string;
    at: string;
    who: string | null;
    patient: string | null;
  }[];
  matches?: (Match & { patient: string })[];
  issues?: Issue[];
}
export interface Donor {
  id: string;
  name: string;
  phone: string;
  sex: string;
  group: string;
  last_donation: string | null;
  deferred: boolean;
  deferred_until: string | null;
  deferral_reason: string;
  gives_from: string | null;
  may_give: boolean;
}
export interface Settings {
  licence: string;
  crossmatch_hours: number;
  return_minutes: number;
  expiring_days: number;
  strict_platelets: boolean;
  extra_tests: string[];
  low_levels: Record<string, Record<string, number>>;
  prices: Record<string, string | null>;
}
export interface SettingsPage extends Settings {
  mandatory_tests: string[];
  most: { crossmatch_hours: number; return_minutes: number };
  definitions: { id: string; title: string }[];
}
export interface Report {
  components: ({ component: string } & Record<string, number>)[];
  discards: { reason: string; count: number }[];
  reactions: Record<string, number>;
}
