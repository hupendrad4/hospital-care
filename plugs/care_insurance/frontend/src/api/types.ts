export interface Page<T> {
  count: number;
  results: T[];
}

export type PayerType = "insurer" | "tpa" | "government_scheme" | "corporate";

export type Status =
  | "draft"
  | "submitted"
  | "queried"
  | "approved"
  | "partially_approved"
  | "rejected"
  | "cancelled"
  | "partially_settled"
  | "settled";

export interface Permissions {
  read: boolean;
  write: boolean;
  decide: boolean;
  settle: boolean;
  manage_payers: boolean;
  read_invoices: boolean;
}

interface Reference {
  id: string;
  name: string;
}

export interface PayerSummary extends Reference {
  payer_type: PayerType;
}

export interface Payer extends PayerSummary {
  code: string | null;
  contact_name: string | null;
  phone_number: string | null;
  email: string | null;
  address: string | null;
  note: string | null;
  is_active: boolean;
}

export interface Policy {
  id: string;
  patient: Reference;
  payer: PayerSummary;
  administrator: PayerSummary | null;
  policy_number: string | null;
  member_number: string;
  policyholder_name: string | null;
  relationship: string;
  valid_from: string;
  valid_to: string;
  sum_insured: string | null;
  status: "active" | "inactive";
  note: string | null;
  is_in_force: boolean;
}

export interface AuditEvent {
  id: string;
  action: string;
  from_status: Status | null;
  to_status: Status | null;
  note: string | null;
  created_date: string;
  created_by: {
    first_name?: string;
    last_name?: string;
    username?: string;
  } | null;
}

export interface PreAuthSummary {
  id: string;
  status: Status;
  diagnosis: string;
  procedure: string | null;
  requested_amount: string;
  approved_amount: string | null;
  payer_reference: string | null;
  submitted_on: string | null;
  valid_until: string | null;
  note: string | null;
  is_expired: boolean;
}

export interface PreAuth extends PreAuthSummary {
  patient: Reference;
  encounter: string;
  policy: Policy;
  parent: string | null;
  total_requested_amount: string;
  total_approved_amount: string;
  days_waiting: number | null;
  exceeds_sum_insured: boolean;
  enhancements: PreAuthSummary[];
  events?: AuditEvent[];
}

export interface Claim {
  id: string;
  number: string;
  status: Status;
  patient: Reference;
  payer: PayerSummary;
  administrator: PayerSummary | null;
  policy: string;
  member_number: string;
  payer_reference: string | null;
  submitted_on: string | null;
  invoiced_amount: string;
  claimed_amount: string;
  approved_amount: string | null;
  settled_amount: string;
  outstanding_amount: string;
  days_outstanding: number | null;
  ageing: string | null;
}

export interface ClaimItem {
  invoice: { id: string; number: string | null; status: string };
  invoice_total: string;
  claimed_amount: string;
  approved_amount: string | null;
  settled_amount: string;
}

export interface Deduction {
  id: string;
  amount: string;
  reason: string;
  borne_by: "patient" | "hospital";
  note: string | null;
}

export interface ClaimDocument {
  id: string;
  document_type: string;
  title: string | null;
  required: boolean;
  status: "pending" | "received" | "not_applicable";
  note: string | null;
  file: Reference | null;
}

export interface Settlement {
  id: string;
  amount: string;
  reference_number: string;
  payment_date: string;
  method: string;
  posted_to_care: boolean;
  note: string | null;
  is_reversed: boolean;
  reversal_reason: string | null;
}

export interface ClaimDetail extends Claim {
  encounter: string | null;
  account: string;
  preauthorization: { id: string; payer_reference: string | null } | null;
  note: string | null;
  items: ClaimItem[];
  deductions: Deduction[];
  documents: ClaimDocument[];
  submissions: {
    id: string;
    revision: number;
    submitted_on: string;
    claimed_amount: string;
    note: string | null;
  }[];
  settlements: Settlement[];
  events: AuditEvent[];
  deducted_amount: string | null;
  hospital_borne_amount: string | null;
  patient_payable_amount: string | null;
}

export interface EligibleInvoice {
  id: string;
  number: string | null;
  title: string | null;
  issue_date: string | null;
  account: Reference;
  total_gross: string;
  outstanding_amount: string;
}

export interface Summary {
  statuses: { status: Status; count: number; claimed_amount: string }[];
  ageing: { bucket: string; count: number; outstanding_amount: string }[];
}

/** Sent by the patient from their own account; not checked yet. */
export interface PatientRequest {
  id: string;
  status: "new" | "accepted" | "refused" | "withdrawn";
  sent_at: string;
  patient: Reference;
  payer: PayerSummary | null;
  payer_name: string;
  member_number: string;
  policyholder_name: string;
  relationship: string;
  valid_to: string | null;
  planned_on: string | null;
  reason: string;
  reply: string;
  decided_at: string | null;
}

export interface PatientRequestDetail extends PatientRequest {
  agreed_at: string;
  encounter: string | null;
  card_url: string | null;
  policies: { id: string; payer: PayerSummary; member_number: string }[];
}
