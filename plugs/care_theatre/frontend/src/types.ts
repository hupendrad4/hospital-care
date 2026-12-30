export type CaseStatus =
  | "requested"
  | "scheduled"
  | "ready"
  | "anaesthesia"
  | "in_progress"
  | "completed"
  | "cancelled";
export type Priority = "elective" | "urgent" | "emergency";
export type Stage =
  | "preoperative"
  | "before_anaesthesia"
  | "before_incision"
  | "before_leaving";
export type Answer = "confirmed" | "not_done" | "not_applicable";
export type NoteKind = "operation" | "anaesthesia";
export type NoteContent = Record<string, string | number | null>;

export interface Page<T> {
  count: number;
  results: T[];
}
export interface User {
  id: string;
  username: string;
  first_name: string;
  last_name: string;
  prefix?: string | null;
  suffix?: string | null;
}
export interface Room {
  id: string;
  is_active: boolean;
  location: { id: string; name: string; status: string };
}
export interface CareLocation {
  id: string;
  name: string;
  form: string;
  status: string;
}
export interface CaseSummary {
  id: string;
  status: CaseStatus;
  priority: Priority;
  procedure_name: string;
  laterality: string;
  scheduled_start: string | null;
  scheduled_end: string | null;
  anaesthesia_start: string | null;
  actual_start: string | null;
  actual_end: string | null;
  patient: {
    id: string;
    name: string;
    gender: string;
    year_of_birth: number | null;
  };
  encounter: string;
  surgeon: User | null;
  anaesthetist: User | null;
  room: Room | null;
}
export interface ChecklistItem {
  key: string;
  text: string;
  critical: boolean;
}
export interface Signoff {
  id: string;
  stage: Stage;
  version: string;
  items: (ChecklistItem & { response: Answer; note: string })[];
  signed_at: string;
  signed_by: User | null;
  voided_at: string | null;
  void_reason: string;
}
export interface Note {
  id: string;
  kind: NoteKind;
  content: NoteContent;
  revision: number;
  signed_at: string | null;
  signed_by: User | null;
  amends: string | null;
  amendment_reason: string;
  modified_date: string;
  updated_by: User | null;
}
export interface Item {
  id: string;
  kind: "implant" | "consumable";
  name: string;
  manufacturer: string;
  lot_number: string;
  serial_number: string;
  expiry_date: string | null;
  quantity: string;
  expired_when_used: boolean;
  /** Where it was taken from; null when it was typed in. */
  stock_location: string | null;
  price: string | null;
  voided_at: string | null;
  void_reason: string;
}
export interface StockRow {
  id: string;
  name: string;
  location: string;
  available: string;
  has_price: boolean;
  expired: boolean;
  lot_number: string;
  expiry_date: string | null;
}
export interface Stock {
  locations: { id: string; name: string }[];
  results: StockRow[];
}
export interface CaseEvent {
  id: string;
  action: string;
  from_status: CaseStatus | "";
  to_status: CaseStatus;
  reason: string;
  created_date: string;
  created_by: User | null;
}
export interface SurgeryCase extends CaseSummary {
  procedure_code: { code: string; display?: string } | null;
  indication: string;
  modified_date: string;
  team: { role: string; user: User | null }[];
  signoffs: Signoff[];
  notes: Note[];
  items: Item[];
  events: CaseEvent[];
  charge_item: { id: string; title: string; status: string; total_price: string } | null;
}
export interface Config {
  permissions: Record<
    | "manage_rooms"
    | "write_case"
    | "progress_case"
    | "sign_checklist"
    | "write_note"
    | "charge",
    boolean
  >;
  checklists: {
    version: string;
    stages: Record<Stage, { title: string; items: ChecklistItem[] }>;
  };
  required_to_sign: Record<NoteKind, string[]>;
}
