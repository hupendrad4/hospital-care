export interface Config {
  manage: boolean;
  /** Set when the person signed in is a doctor with a list. */
  me: string | null;
  hospital: string;
  can_move: boolean;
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
  label: string;
  fee: boolean;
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
