export interface Item {
  id: string;
  name: string;
}
export interface Supplier extends Item {
  phone: string;
  gstin: string;
}
export interface Settings {
  approval_limit: string | null;
  cash_start: string | null;
  opening_cash: string;
  upi_id?: string;
  upi_name?: string;
}
export interface Category extends Item {
  posts_to: string;
  gst_credit: "none" | "shared" | "full";
}
export interface Config {
  permissions: Record<"view" | "enter" | "approve" | "close" | "manage", boolean>;
  today: string;
  approval_limit: number | null;
  cash_start: string | null;
  opening_cash: number;
  upi_id: string;
  upi_name: string;
  gstin: string;
  /** Once cash is counted the start is fixed. */
  cash_started: boolean;
  /** Newest first, only for people who manage the settings. */
  changes: { by: string; at: string; from: Settings; to: Settings }[];
  categories: Category[];
  suppliers: Supplier[];
}
export interface Amount {
  name: string;
  amount: number;
}
export interface Summary {
  first: string;
  last: string;
  income: number;
  refunded: number;
  sources: Amount[];
  expenses: number;
  categories: Amount[];
  left: number;
  days: { date: string; income: number; expenses: number }[];
  cash_difference: number;
  unpaid: number;
  overdue: number;
  waiting: number;
}
export interface Export {
  file: string;
  csv: string;
  rows: number;
}
export type Status = "waiting" | "approved" | "refused" | "cancelled";
export interface Expense {
  id: string;
  number: number;
  date: string;
  category: Item;
  supplier: Item | null;
  amount: number;
  tax_amount: number | null;
  paid: number;
  bill_number: string;
  due_date: string | null;
  note: string;
  status: Status;
  version: number;
  entered_by: string | null;
}
export interface Movement {
  id: string;
  date: string;
  entered_date: string;
  amount: number;
  reference: string;
  by: string | null;
  cancelled: boolean;
  cancelled_by: string | null;
  cancel_reason: string;
  reversed_on: string | null;
}
export interface ExpenseDetails extends Expense {
  /** This person entered or changed it, so someone else must approve it. */
  own: boolean;
  payments: (Movement & { method: string })[];
  events: {
    action: string;
    reason: string;
    changes: { field: string; from: string | null; to: string | null }[];
    by: string | null;
    at: string;
  }[];
}
/** The day a cash entry went to, when its own day was already closed. */
export interface Moved {
  moved_to?: string | null;
}
export interface CashFigures {
  first: string;
  last: string;
  opening: number;
  received: number;
  late: number;
  spent: number;
  to_bank: number;
  from_bank: number;
  expected: number;
}
export interface Count extends CashFigures {
  id: string;
  counted: number;
  difference: number;
  notes: Record<string, number | string>;
  explanation: string;
  status: "counted" | "confirmed" | "reopened";
  counted_by: string | null;
  counted_at: string;
  confirmed_by: string | null;
  reopened_by: string | null;
  reopen_reason: string;
  changed: number;
}
export interface Cash {
  started: boolean;
  first: string;
  today: string;
  open: (CashFigures & { refunds: number }) | null;
  own_count?: boolean;
  counts: Count[];
  moves: (Movement & { kind: "to_bank" | "from_bank" })[];
}

interface Tax {
  value: number;
  cgst: number;
  sgst: number;
  igst: number;
}
export interface GstMonth {
  month: string;
  gstin: string;
  totals: Tax & { tax: number; exempt: number };
  credit: { full: number; shared: number; exempt_share: number; given_back: number };
  to_pay: number;
  sales: (Tax & { treatment: string; rate: number; refund: boolean })[];
  bills: Partial<
    Record<
      "bills" | "refunds",
      { first: string | null; last: string | null; count: number; cancelled: number }
    >
  > & { wrong_numbers: number; wrong_example: string };
  unsorted: { title: string; value: number }[];
  not_claimed: { number: number; date: string; supplier: string; tax: number }[];
}
export interface GstItem {
  id: string;
  title: string;
  category: string;
  price: number | null;
  total: number | null;
  rate: number;
  not_admitted: boolean;
  treatment: string;
  code: string;
}
export interface Account {
  key: string;
  name: string;
  group: "asset" | "liability" | "capital" | "income" | "expense";
  built_in: boolean;
  opening: number;
  debit: number;
  credit: number;
  closing: number;
}
interface GstShort {
  value: string;
  tax: string;
  to_pay: string;
}
export interface Ledger {
  first: string;
  last: string;
  starts: string;
  accounts: Account[];
  received: number;
  months: {
    month: string;
    by: string | null;
    at: string;
    gst: GstShort;
    reopened_by: string | null;
    reopened_at: string | null;
    reopen_reason: string;
  }[];
}
export interface AccountLines {
  opening: number;
  closing: number;
  more: boolean;
  lines: {
    date: string;
    kind: string;
    note: string;
    ref: string;
    amount: number;
    balance: number;
  }[];
}
export interface ChangedMonth {
  accounts: { name: string; built_in: boolean; then: number; now: number }[];
  gst: GstShort | null;
}
export interface Entries {
  entries: {
    id: string;
    date: string;
    note: string;
    by: string | null;
    cancelled: boolean;
    cancelled_by: string | null;
    cancel_reason: string;
    lines: { name: string; amount: number }[];
  }[];
  accounts: { key: string; name: string; group: Account["group"] }[];
}
export interface OnlinePayments {
  ready: boolean;
  is_test: boolean;
  payments: {
    id: string;
    bill: string;
    amount: number;
    status: "new" | "open" | "paid" | "expired" | "cancelled" | "failed";
    is_test: boolean;
    is_extra: boolean;
    made_at: string;
    paid_at: string | null;
    by: string | null;
  }[];
}
