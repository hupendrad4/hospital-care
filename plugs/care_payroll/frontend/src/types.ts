export interface Config {
  permissions: Record<"own" | "mark" | "leave" | "view" | "manage", boolean>;
  today: string;
  user: string;
  hospital: string;
  early_minutes: number;
  grace_minutes: number;
}
export interface Person {
  id: string;
  name: string;
  username: string;
}
export type Outcome = "worked" | "half" | "absent";
export type State = Outcome | "not_marked" | "missing" | "due" | "later";
export interface Change {
  at: string;
  by: string;
  step: "arrived" | "left" | "marked";
  outcome: Outcome;
  late: boolean;
  left_early: boolean;
  reason: string;
}
export interface Duty {
  id: string;
  user: Person;
  day: string;
  start: string;
  end: string;
  shift: string;
  location: { id: string; name: string } | null;
  state: State;
  late: boolean;
  left_early: boolean;
  arrived_at: string | null;
  left_at: string | null;
  reason: string;
  marked_by: string | null;
  version: number;
  changes: Change[];
  can_mark: boolean;
  can_arrive?: boolean;
  can_leave?: boolean;
}
export interface DayBoard {
  day: string;
  now: string;
  duties: Duty[];
  on_leave: Person[];
}
export interface LeaveLeft {
  kind: string;
  days: number | null;
  own: boolean;
  used: number;
  left: number | null;
}
export interface Mine {
  now: Duty[];
  month: string;
  days: Duty[];
  year: number;
  leave: LeaveLeft[];
}
export interface Balances {
  year: number;
  defaults: Record<string, number | null>;
  people: { user: Person; leave: LeaveLeft[] }[];
}
export type Item = "pf" | "esi" | "pt" | "tds";
export type Direction = "add" | "deduct";
export interface SlipLine {
  name: string;
  direction: Direction;
  percent: string | null;
  once?: boolean;
  /** Built in: "pf", "esi", "pt" or "tds". The name is then translated. */
  code?: Item;
  not_taxable?: boolean;
  amount: string;
}
export interface Slip {
  /** Only once the month is final. */
  id?: string;
  month?: string;
  finalised_at?: string;
  hospital?: string;
  address?: string;
  jobs?: string[];
  paid_on?: string | null;
  paid_method?: string;
  user: Person;
  days: {
    month: number;
    employed: number;
    paid_leave: number;
    unpaid_leave: number;
    absent: number;
    half: number;
    not_marked: number;
    unpaid: string;
    paid: string;
  };
  salary_parts: { amount: string; days: number; first: string; last: string }[];
  salary: string;
  cut: string;
  earned: string;
  lines: SlipLine[];
  added: string;
  deducted: string;
  net: string;
  /** Only when PF, ESI or a tax is on. */
  legal?: {
    gross: string;
    wages: string;
    employer?: Record<string, string>;
    tax?: {
      year: number;
      income: string;
      taxable: string;
      year_tax: string;
      before: string;
      month: string;
      months_left: number;
      regime: string;
      fixed: boolean;
      gaps: string[];
    };
  };
}
export interface Extra {
  id: string;
  user: Person;
  direction: Direction;
  amount: string;
  note: string;
  is_taxable: boolean;
  by: string | null;
}
export interface Month {
  month: string;
  final: {
    by: string | null;
    at: string;
    unmarked: number;
    note: string;
  } | null;
  earlier: {
    final_by: string | null;
    final_at: string;
    reopened_by: string | null;
    reopened_at: string;
    reason: string;
  }[];
  slips: Slip[];
  net: string;
  /** Only while the month is a draft. */
  stamp?: string;
  without_salary?: string[];
  not_yet?: string | null;
  adjustments?: Extra[];
}
export interface PayLine {
  id: string;
  name: string;
  direction: Direction;
  is_percent: boolean;
  value: string;
  for_everyone: boolean;
  is_taxable: boolean;
  is_wages: boolean;
}
export interface PayPerson extends Person {
  here: boolean;
  jobs: string[];
  salaries: {
    id: string;
    amount: string;
    start: string;
    basic_percent: string | null;
    by: string | null;
    at: string;
  }[];
  lines: Record<string, { applies: boolean; value: string | null }>;
}
export interface People {
  lines: PayLine[];
  people: PayPerson[];
}

export interface LegalSettings extends Record<Item, string> {
  basic_percent: string;
  state: string;
  pf_code: string;
  esi_code: string;
  pt_number: string;
  tan: string;
}
export interface Slab {
  who: string;
  up_to: string | null;
  amount: string;
  special: string;
}
export type RateData = {
  slabs?: Slab[];
  special_month?: number | null;
} & Record<string, unknown>;
export interface Rate {
  kind: Item;
  start: string;
  /** Only a row the hospital entered itself. */
  id: string | null;
  now: boolean;
  data: RateData;
}
interface Edited {
  at: string;
  by: string;
  what: string[];
}
export interface Legal {
  settings: LegalSettings;
  states: Record<string, string>;
  rates: Rate[];
  similar: Partial<Record<Item, string[]>>;
  tax_checked: boolean;
  changes: Edited[];
}
export interface StaffDetails {
  user: Person;
  gender: string;
  details: {
    pf: boolean;
    pension: boolean;
    pf_full: boolean;
    esi_disabled: boolean;
    age_group: string;
    pan: string;
    uan: string;
    esi_number: string;
    bank_account: string;
    ifsc: string;
    bank_holder: string;
  };
  tax: {
    year: number;
    regime: string;
    section_80c: string;
    other_deductions: string;
    other_income: string;
    other_tds: string;
    before_until: string;
    before_income: string;
    before_tds: string;
    fixed_tds: string | null;
  };
  changes: Edited[];
}
export interface Returns {
  rows: Record<Item | "bank", Record<string, string>[]>;
  totals: Record<Item | "bank", Record<string, string>>;
  due: Partial<Record<Item | "bank", string>>;
  ecr: string;
}
