export interface Config {
  permissions: Record<"hospital" | "money" | "stock" | "set_level", boolean>;
}
export interface BedCounts {
  total: number;
  occupied: number;
  reserved: number;
  cleaning: number;
  out_of_use: number;
  free: number;
}
export type ActivityName =
  | "admissions"
  | "outpatients"
  | "emergencies"
  | "discharges"
  | "surgeries";
export interface Amount {
  /** null means everything not named separately. */
  name: string | null;
  amount: number;
}
export type ActivityDay = Record<ActivityName, number> & {
  date: string;
  /** null for days still to come. */
  patients_in_beds: number | null;
};
export interface MoneyDay {
  date: string;
  billed: number;
  collected: number;
}
/** Parts a person may not see are left out by the server. */
export interface Summary {
  first: string;
  last: string;
  today: string;
  activity?: {
    totals: Record<ActivityName | "deaths", number> & {
      average_stay_days: number | null;
    };
    days: ActivityDay[];
  };
  /** False: the hospital's plan has no operation theatre. */
  surgeries?: boolean;
  /** Missing when the plan has no beds. */
  beds?: BedCounts & { categories: (BedCounts & { name: string | null })[] };
  money?: {
    totals: { billed: number; collected: number; refunded: number };
    days: MoneyDay[];
    methods: Amount[];
    sources: Amount[];
    services: Amount[];
    now: {
      unpaid: number;
      unpaid_accounts: number;
      advance: number;
      not_billed: number;
      most_owed: { account: string; patient: string; amount: number }[];
    };
  };
}
export interface StockItem {
  product: string;
  name: string;
  location: { id: string; name: string };
  quantity: string;
  minimum: string | null;
  state: "enough" | "low" | "none";
}
export interface Batch {
  name: string;
  location: string;
  lot_number: string;
  quantity: string;
  expiry_date: string;
  expired: boolean;
}
export interface Stock {
  items: StockItem[];
  expiring: Batch[];
}
