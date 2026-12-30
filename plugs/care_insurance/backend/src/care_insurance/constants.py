from enum import Enum


class PayerType(str, Enum):
    insurer = "insurer"
    tpa = "tpa"
    government_scheme = "government_scheme"
    corporate = "corporate"


class Relationship(str, Enum):
    self = "self"
    spouse = "spouse"
    child = "child"
    parent = "parent"
    parent_in_law = "parent_in_law"
    sibling = "sibling"
    other = "other"


class PolicyStatus(str, Enum):
    active = "active"
    inactive = "inactive"


class Status(str, Enum):
    draft = "draft"
    submitted = "submitted"
    queried = "queried"
    approved = "approved"
    partially_approved = "partially_approved"
    rejected = "rejected"
    cancelled = "cancelled"
    # Claims only
    partially_settled = "partially_settled"
    settled = "settled"


APPROVED = {Status.approved.value, Status.partially_approved.value}
DECIDED = APPROVED | {Status.partially_settled.value, Status.settled.value}
AWAITING_PAYER = {Status.submitted.value, Status.queried.value}
# Money is still expected on these claims.
OPEN_CLAIM = AWAITING_PAYER | APPROVED | {Status.partially_settled.value}

# Action -> statuses it may start from. Anything else is refused.
PREAUTH_TRANSITIONS = {
    "update": {"draft"},
    "submit": {"draft"},
    "query": {"submitted"},
    "respond": {"queried"},
    "approve": AWAITING_PAYER,
    "reject": AWAITING_PAYER,
    "enhance": APPROVED,
    "cancel": {"draft"} | AWAITING_PAYER | APPROVED,
}
CLAIM_TRANSITIONS = {
    "update": {"draft"},
    "submit": {"draft"},
    "query": {"submitted"},
    "respond": {"queried"},
    "approve": AWAITING_PAYER,
    "reject": AWAITING_PAYER,
    "resubmit": {"rejected", "partially_approved"},
    "revise_decision": DECIDED,
    "settle": APPROVED | {"partially_settled"},
    "reverse_settlement": {"partially_settled", "settled"},
    "cancel": {"draft", "rejected"} | AWAITING_PAYER | APPROVED,
}


class DeductionReason(str, Enum):
    non_payable_item = "non_payable_item"
    co_payment = "co_payment"
    deductible = "deductible"
    room_rent_limit = "room_rent_limit"
    sub_limit = "sub_limit"
    sum_insured_exhausted = "sum_insured_exhausted"
    tariff_difference = "tariff_difference"
    network_discount = "network_discount"
    missing_document = "missing_document"
    other = "other"


class BorneBy(str, Enum):
    patient = "patient"
    hospital = "hospital"


class DocumentType(str, Enum):
    claim_form = "claim_form"
    identity_proof = "identity_proof"
    policy_card = "policy_card"
    preauth_letter = "preauth_letter"
    discharge_summary = "discharge_summary"
    final_bill = "final_bill"
    investigation_reports = "investigation_reports"
    pharmacy_bills = "pharmacy_bills"
    operation_notes = "operation_notes"
    implant_invoice = "implant_invoice"
    other = "other"


class DocumentStatus(str, Enum):
    pending = "pending"
    received = "received"
    not_applicable = "not_applicable"


# (type, required). Staff can mark an item not applicable or add others.
DEFAULT_CHECKLIST = (
    (DocumentType.claim_form, True),
    (DocumentType.identity_proof, True),
    (DocumentType.policy_card, True),
    (DocumentType.discharge_summary, True),
    (DocumentType.final_bill, True),
    (DocumentType.preauth_letter, False),
    (DocumentType.investigation_reports, False),
    (DocumentType.pharmacy_bills, False),
    (DocumentType.operation_notes, False),
)

# (label, minimum days, maximum days)
AGEING_BUCKETS = (
    ("0-30", 0, 30),
    ("31-60", 31, 60),
    ("61-90", 61, 90),
    ("90+", 91, None),
)
