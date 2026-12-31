export interface Config {
  manage: boolean;
  /** Set when the person signed in is a doctor with a list. */
  me: string | null;
  hospital: string;
  can_move: boolean;
  take_fee: boolean;
  /** Where the hospital receives UPI money. */
  upi: { id: string; name: string } | null;
  /** A payment company is set up. */
  online: boolean;
}
export type State = "expected" | "waiting" | "with_doctor" | "done" | "missed";
export interface Doctor {
  id: string;
  name: string;
  room: string | null;
}
export interface Patient {
  doctor: string;
  state: State;
  token: string | null;
  queue: string | null;
  label: string | null;
  /** The doctor wants to see this patient again. */
  again: boolean;
  booking: string | null;
  time: string | null;
  online: boolean;
  since: string | null;
  name: string | null;
  phone: string | null;
  fee: { state: "none" | "due" | "paid"; amount: string } | null;
}
export interface Today {
  day: string;
  doctors: Doctor[];
  patients: Patient[];
}
export interface Found {
  partial_id: string;
  name: string;
  gender: string;
}
export interface Given {
  /** Null while the fee is still to be paid. */
  label: string | null;
  fee: boolean;
  paid?: boolean;
  booking?: string;
  due?: string;
}
export interface Paid {
  label: string | null;
  paid: boolean;
}
export interface Link {
  url: string;
  amount: string;
  is_test: boolean;
}
export interface Screen {
  id: string;
  name: string;
  doctors: string[];
  show_names: boolean;
  speak: boolean;
  language: "en" | "hi" | "mr";
  path: string;
}
