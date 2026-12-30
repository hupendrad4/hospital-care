export interface Config {
  permissions: Record<"view" | "run" | "manage" | "charge" | "own", boolean>;
  today: string;
  facility: string;
  warn_days: number;
}

export type Status =
  | "requested"
  | "assigned"
  | "left"
  | "reached"
  | "picked_up"
  | "arrived"
  | "finished"
  | "cancelled";
export type Step = Exclude<Status, "cancelled">;
export type Urgency = "emergency" | "urgent" | "routine";
export type TripKind = "to_hospital" | "transfer" | "home";
export type VehicleKind = "basic" | "advanced" | "transport" | "hearse" | "other";
export type Paper =
  | "insurance_until"
  | "fitness_until"
  | "pollution_until"
  | "service_due";

export interface Person {
  id: string;
  name: string;
  username: string;
}

export interface Trip {
  id: string;
  kind: TripKind;
  urgency: Urgency;
  status: Status;
  ahead: boolean;
  wanted_at: string;
  vehicle: { id: string; registration: string; kind: VehicleKind } | null;
  driver: Person | null;
  helper: Person | null;
  start: string | null;
  until: string | null;
  late: boolean;
  times: Record<Step, string | null>;
  response_minutes: number | null;
  waiting_since?: string;
  full: false;
}

/** Only the desk and the crew of the trip get this much. */
export interface FullTrip extends Omit<Trip, "full"> {
  full: true;
  caller_name: string;
  caller_phone: string;
  patient_name: string;
  pickup: string;
  drop: string;
  reason: string;
  linked: "visit" | "patient" | null;
  odometer_start: number | null;
  odometer_end: number | null;
  km: number | null;
  last_reading: number | null;
  expired_reason: string;
  needs_reason: boolean;
  cancel_reason: string;
  cancelled_at: string | null;
}

export interface Money {
  state: "on_bill" | "not_on_bill" | "to_collect" | null;
  amount: string | null;
  note: string;
}

export interface TripDetail extends FullTrip {
  money: Money;
  events: { what: string; note: string; at: string; by: string | null }[];
}

export interface Papers {
  expired: Paper[];
  soon: Paper[];
  missing: Paper[];
}

export interface Vehicle extends Record<Paper, string | null> {
  id: string;
  registration: string;
  kind: VehicleKind;
  state: "available" | "servicing" | "out_of_use";
  state_reason: string;
  equipment: string[];
  missing: string[];
  checked_at: string | null;
  checked_by: string | null;
  odometer: number;
  papers: Papers;
}

export interface BoardVehicle extends Vehicle {
  trip: Pick<Trip, "id" | "status" | "until" | "late"> | null;
  next: string | null;
}

export interface Board {
  now: string;
  waiting: (Trip | FullTrip)[];
  active: (Trip | FullTrip)[];
  ahead: (Trip | FullTrip)[];
  vehicles: BoardVehicle[];
}

export interface Choices {
  vehicles: (Vehicle & { busy: string | null; usable: boolean })[];
  crew: (Person & {
    may_drive: boolean;
    licence_expired: boolean;
    busy: string | null;
  })[];
}

export interface Visit {
  id: string;
  name: string;
  gender: string;
  year_of_birth: number | null;
  status: string;
  date: string;
}

export interface CrewRow extends Person {
  jobs: string[];
  crew: boolean;
  may_drive: boolean;
  licence_until: string | null;
  licence: "ok" | "soon" | "expired" | null;
}

export interface PriceItem {
  id: string;
  title: string;
  price: string | null;
  taxed: boolean;
  active: boolean;
}

export interface Prices {
  prices: {
    kind: VehicleKind;
    item: PriceItem | null;
    included_km: number;
    per_km: string;
  }[];
  items: PriceItem[];
}

export interface History {
  totals: {
    count: number;
    finished: number;
    cancelled: number;
    km: number;
    response_minutes: number | null;
    no_price: number;
    on_bill: string;
    not_on_bill: string;
    to_collect: string;
  };
  results: (FullTrip & { money: Money })[];
  page: number;
}
