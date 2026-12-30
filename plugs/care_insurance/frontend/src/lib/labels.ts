const LABELS: Record<string, string> = {
  tpa: "TPA",
  self: "Self",
  parent_in_law: "Parent-in-law",
  preauth_letter: "Pre-authorisation letter",
  co_payment: "Co-payment",
  sub_limit: "Sub-limit",
  non_payable_item: "Non-payable item",
  create: "Created",
  update: "Edited",
  submit: "Marked as submitted",
  query: "Query recorded",
  respond: "Query answered",
  approve: "Approval recorded",
  reject: "Rejection recorded",
  resubmit: "Marked as resubmitted",
  revise_decision: "Decision revised",
  settle: "Settlement recorded",
  reverse_settlement: "Settlement reversed",
  cancel: "Cancelled",
  enhance: "Enhancement requested",
  add_document: "Document added",
  update_document: "Document updated",
};

/** `partially_approved` -> `Partially approved`. */
export function label(value: string): string {
  const text = value.replaceAll("_", " ");
  return LABELS[value] ?? text.charAt(0).toUpperCase() + text.slice(1);
}

export const PAYER_TYPES = [
  "insurer",
  "tpa",
  "government_scheme",
  "corporate",
] as const;

export const RELATIONSHIPS = [
  "self",
  "spouse",
  "child",
  "parent",
  "parent_in_law",
  "sibling",
  "other",
] as const;

export const DEDUCTION_REASONS = [
  "non_payable_item",
  "co_payment",
  "deductible",
  "room_rent_limit",
  "sub_limit",
  "sum_insured_exhausted",
  "tariff_difference",
  "network_discount",
  "missing_document",
  "other",
] as const;

export const DOCUMENT_TYPES = [
  "claim_form",
  "identity_proof",
  "policy_card",
  "preauth_letter",
  "discharge_summary",
  "final_bill",
  "investigation_reports",
  "pharmacy_bills",
  "operation_notes",
  "implant_invoice",
  "other",
] as const;

/** CARE's payment method codes. */
export const PAYMENT_METHODS: Record<string, string> = {
  ddpo: "Bank transfer",
  chck: "Cheque",
  cchk: "Cashier's cheque",
  debc: "Debit card",
  ccca: "Credit card",
  cdac: "Credit or debit account",
  cash: "Cash",
};
