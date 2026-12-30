import datetime
from decimal import Decimal
from typing import Annotated, Literal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from pydantic import (
    UUID4,
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from care.emr.resources.base import EMRResource, PhoneNumber
from care.emr.resources.payment_reconciliation.spec import (
    PaymentReconciliationPaymentMethodOptions,
)
from care.utils.rounding.rounding import care_round
from care.utils.time_util import care_now

from .constants import (
    AGEING_BUCKETS,
    APPROVED,
    OPEN_CLAIM,
    BorneBy,
    DeductionReason,
    DocumentStatus,
    DocumentType,
    PayerType,
    PolicyStatus,
    Relationship,
)
from .models import (
    Claim,
    ClaimDeduction,
    ClaimDocument,
    ClaimSubmission,
    InsuranceEvent,
    PatientPolicy,
    Payer,
    PreAuthorization,
    Settlement,
)

MoneyInput = Annotated[
    Decimal, Field(max_digits=16, decimal_places=settings.ACCOUNTING_PRECISION)
]
PositiveMoney = Annotated[MoneyInput, Field(gt=0)]
NonNegativeMoney = Annotated[MoneyInput, Field(ge=0)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]
RequiredText = Annotated[Text, StringConstraints(min_length=1)]
Short = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
]


def check_email(value):
    try:
        validate_email(value)
    except ValidationError as e:
        raise ValueError("Enter a valid email address") from e
    return value


Email = Annotated[str, StringConstraints(max_length=254), AfterValidator(check_email)]


def money(value):
    return None if value is None else str(care_round(Decimal(value)))


def today():
    return care_now().date()


class InsuranceResource(EMRResource):
    """CARE resource that keeps native types and applies explicit nulls.

    CARE's `de_serialize` dumps to JSON and skips defaults, which would put
    strings into Decimal and date fields and ignore a field being cleared.
    """

    def de_serialize(self, obj=None, partial=False):
        is_update = obj is not None
        obj = obj or self.__model__()
        fields = set(self.get_database_mapping()) - {"id", "external_id", "meta"}
        dump = self.model_dump(exclude_unset=is_update)
        for name in fields & set(dump) - set(self.__exclude__):
            value = dump[name]
            setattr(obj, name, getattr(value, "value", value))
        self.perform_extra_deserialization(is_update, obj)
        return obj


class ReadResource(EMRResource):
    id: UUID4
    created_date: datetime.datetime | None = None
    modified_date: datetime.datetime | None = None
    created_by: dict | None = None

    @classmethod
    def perform_extra_serialization(cls, mapping, obj):
        mapping["id"] = obj.external_id
        cls.serialize_audit_users(mapping, obj)
        mapping.pop("updated_by", None)
        for name in cls.__money__:
            mapping[name] = money(getattr(obj, name))

    __money__ = ()


# --- Payers -----------------------------------------------------------------


class PayerWriteSpec(InsuranceResource):
    __model__ = Payer

    name: Name
    payer_type: PayerType
    code: Short | None = None
    contact_name: Name | None = None
    phone_number: PhoneNumber | None = Field(None, max_length=14)
    email: Email | None = None
    address: Text | None = None
    note: Text | None = None
    is_active: bool = True


class PayerUpdateSpec(PayerWriteSpec):
    # The type decides which records may use a payer, so it is fixed.
    __exclude__ = ["payer_type"]

    name: Name = ""
    payer_type: PayerType | None = None


class PayerReadSpec(ReadResource):
    __model__ = Payer

    name: str
    payer_type: str
    code: str | None
    contact_name: str | None
    phone_number: str | None
    email: str | None
    address: str | None
    note: str | None
    is_active: bool


def payer_summary(payer):
    return payer and {
        "id": str(payer.external_id),
        "name": payer.name,
        "payer_type": payer.payer_type,
    }


def patient_summary(patient):
    return {"id": str(patient.external_id), "name": patient.name}


# --- Policies ---------------------------------------------------------------


class PolicyUpdateSpec(InsuranceResource):
    __model__ = PatientPolicy
    __exclude__ = ["patient", "payer", "administrator"]

    administrator: UUID4 | None = None
    policy_number: Short | None = None
    member_number: Short = ""
    policyholder_name: Name | None = None
    relationship: Relationship = Relationship.self
    valid_from: datetime.date = None
    valid_to: datetime.date = None
    sum_insured: PositiveMoney | None = None
    status: PolicyStatus = PolicyStatus.active
    note: Text | None = None


class PolicyWriteSpec(PolicyUpdateSpec):
    patient: UUID4
    payer: UUID4
    member_number: Short
    relationship: Relationship
    valid_from: datetime.date
    valid_to: datetime.date


class PolicyReadSpec(ReadResource):
    __model__ = PatientPolicy
    __money__ = ("sum_insured",)

    patient: dict
    payer: dict
    administrator: dict | None
    policy_number: str | None
    member_number: str
    policyholder_name: str | None
    relationship: str
    valid_from: datetime.date
    valid_to: datetime.date
    sum_insured: str | None
    status: str
    note: str | None
    is_in_force: bool

    @classmethod
    def perform_extra_serialization(cls, mapping, obj):
        super().perform_extra_serialization(mapping, obj)
        mapping["patient"] = patient_summary(obj.patient)
        mapping["payer"] = payer_summary(obj.payer)
        mapping["administrator"] = payer_summary(obj.administrator)
        mapping["is_in_force"] = (
            obj.status == PolicyStatus.active.value
            and obj.valid_from <= today() <= obj.valid_to
        )


# --- Shared requests --------------------------------------------------------


class StrictRequest(BaseModel):
    """Reject unknown fields so a mistyped amount is never silently dropped."""

    model_config = ConfigDict(extra="forbid")


class NoteRequest(StrictRequest):
    note: RequiredText


class ReasonRequest(StrictRequest):
    reason: RequiredText


class SubmitRequest(StrictRequest):
    submitted_on: datetime.date | None = None
    payer_reference: Short | None = None
    note: Text | None = None


# --- Pre-authorisation ------------------------------------------------------


class PreAuthUpdateSpec(BaseModel):
    diagnosis: RequiredText = None
    procedure: Text | None = None
    requested_amount: PositiveMoney = None
    note: Text | None = None


class PreAuthWriteSpec(PreAuthUpdateSpec):
    policy: UUID4
    encounter: UUID4
    diagnosis: RequiredText
    requested_amount: PositiveMoney


class PreAuthApproveRequest(StrictRequest):
    approved_amount: PositiveMoney
    valid_until: datetime.date
    reference: Short | None = None
    note: Text | None = None


class EnhanceRequest(StrictRequest):
    requested_amount: PositiveMoney
    note: RequiredText


class EventReadSpec(ReadResource):
    __model__ = InsuranceEvent

    action: str
    from_status: str | None
    to_status: str | None
    note: str | None
    data: dict


def read_all(spec, queryset):
    return [spec.serialize(row).to_json() for row in queryset]


class PreAuthMinimalSpec(ReadResource):
    __model__ = PreAuthorization
    __money__ = ("requested_amount", "approved_amount")

    status: str
    diagnosis: str
    procedure: str | None
    requested_amount: str
    approved_amount: str | None
    payer_reference: str | None
    submitted_on: datetime.date | None
    valid_until: datetime.date | None
    note: str | None
    is_expired: bool

    @classmethod
    def perform_extra_serialization(cls, mapping, obj):
        super().perform_extra_serialization(mapping, obj)
        mapping["is_expired"] = bool(
            obj.status in APPROVED and obj.valid_until and obj.valid_until < today()
        )


class PreAuthReadSpec(PreAuthMinimalSpec):
    patient: dict
    encounter: str
    policy: dict
    parent: str | None
    total_requested_amount: str
    total_approved_amount: str
    days_waiting: int | None
    exceeds_sum_insured: bool
    enhancements: list[dict]

    @classmethod
    def perform_extra_serialization(cls, mapping, obj):
        super().perform_extra_serialization(mapping, obj)
        children = list(obj.enhancements.all())
        family = [obj, *children]
        dead = {"rejected", "cancelled"}
        requested = sum(
            (p.requested_amount for p in family if p.status not in dead), Decimal(0)
        )
        approved = sum(
            (p.approved_amount or 0 for p in family if p.status in APPROVED),
            Decimal(0),
        )
        mapping["patient"] = patient_summary(obj.patient)
        mapping["encounter"] = str(obj.encounter.external_id)
        mapping["policy"] = PolicyReadSpec.serialize(obj.policy).to_json()
        mapping["parent"] = str(obj.parent.external_id) if obj.parent else None
        mapping["enhancements"] = [
            PreAuthMinimalSpec.serialize(child).to_json() for child in children
        ]
        mapping["total_requested_amount"] = money(requested)
        mapping["total_approved_amount"] = money(approved)
        waiting = obj.submitted_on and obj.status in ("submitted", "queried")
        mapping["days_waiting"] = (today() - obj.submitted_on).days if waiting else None
        limit = obj.policy.sum_insured
        mapping["exceeds_sum_insured"] = limit is not None and requested > limit


class PreAuthRetrieveSpec(PreAuthReadSpec):
    events: list[dict]

    @classmethod
    def perform_extra_serialization(cls, mapping, obj):
        super().perform_extra_serialization(mapping, obj)
        mapping["events"] = read_all(EventReadSpec, obj.events.order_by("-id"))


# --- Claims -----------------------------------------------------------------


class ClaimItemInput(StrictRequest):
    invoice: UUID4
    claimed_amount: PositiveMoney


ClaimItems = Annotated[list[ClaimItemInput], Field(min_length=1, max_length=50)]


class ClaimUpdateSpec(BaseModel):
    items: ClaimItems = None
    preauthorization: UUID4 | None = None
    note: Text | None = None


class ClaimWriteSpec(ClaimUpdateSpec):
    policy: UUID4
    items: ClaimItems


class RespondRequest(NoteRequest):
    items: ClaimItems | None = None


class ApprovedItemInput(StrictRequest):
    invoice: UUID4
    approved_amount: NonNegativeMoney


class DeductionInput(StrictRequest):
    amount: PositiveMoney
    reason: DeductionReason
    borne_by: BorneBy = BorneBy.patient
    note: Text | None = None


class ApproveRequest(StrictRequest):
    items: Annotated[list[ApprovedItemInput], Field(min_length=1, max_length=50)]
    deductions: Annotated[list[DeductionInput], Field(max_length=100)] = []
    payer_reference: Short | None = None
    note: Text | None = None


class ReviseDecisionRequest(ApproveRequest):
    reason: RequiredText


class SettleRequest(StrictRequest):
    amount: PositiveMoney
    reference_number: Name
    payment_date: datetime.date
    method: PaymentReconciliationPaymentMethodOptions
    post_to_care: bool = True
    note: Text | None = None


class ReverseSettlementRequest(ReasonRequest):
    settlement: UUID4


class DocumentAddRequest(StrictRequest):
    document_type: DocumentType
    title: Name | None = None
    required: bool = False


class DocumentUpdateRequest(StrictRequest):
    document: UUID4
    status: DocumentStatus
    file: UUID4 | None = None
    note: Text | None = None


class DeductionReadSpec(ReadResource):
    __model__ = ClaimDeduction
    __money__ = ("amount",)

    amount: str
    reason: str
    borne_by: str
    note: str | None


class SubmissionReadSpec(ReadResource):
    __model__ = ClaimSubmission
    __money__ = ("claimed_amount",)

    # Not "version": CARE puts its own spec version in that key.
    revision: int
    submitted_on: datetime.date
    claimed_amount: str
    snapshot: dict
    note: str | None

    @classmethod
    def perform_extra_serialization(cls, mapping, obj):
        super().perform_extra_serialization(mapping, obj)
        mapping["revision"] = obj.version


class DocumentReadSpec(ReadResource):
    __model__ = ClaimDocument

    document_type: str
    title: str | None
    required: bool
    status: str
    note: str | None
    file: dict | None

    @classmethod
    def perform_extra_serialization(cls, mapping, obj):
        super().perform_extra_serialization(mapping, obj)
        # CARE's file API decides who may open it, so no signed URL here.
        mapping["file"] = obj.file and {
            "id": str(obj.file.external_id),
            "name": obj.file.name,
        }


class SettlementReadSpec(ReadResource):
    __model__ = Settlement
    __money__ = ("amount",)

    amount: str
    reference_number: str
    payment_date: datetime.date
    method: str
    posted_to_care: bool
    note: str | None
    is_reversed: bool
    reversal_reason: str | None
    allocations: list[dict]

    @classmethod
    def perform_extra_serialization(cls, mapping, obj):
        super().perform_extra_serialization(mapping, obj)
        mapping["allocations"] = [
            {
                "invoice": str(row.item.invoice.external_id),
                "amount": money(row.amount),
                "payment": str(row.payment.external_id) if row.payment else None,
            }
            for row in obj.allocations.select_related("item__invoice", "payment")
        ]


def ageing_bucket(days):
    for label, low, high in AGEING_BUCKETS:
        if days >= low and (high is None or days <= high):
            return label
    return AGEING_BUCKETS[0][0]


class ClaimReadSpec(ReadResource):
    __model__ = Claim
    __money__ = (
        "invoiced_amount",
        "claimed_amount",
        "approved_amount",
        "settled_amount",
    )

    number: str
    status: str
    patient: dict
    payer: dict
    administrator: dict | None
    policy: str
    member_number: str
    payer_reference: str | None
    submitted_on: datetime.date | None
    invoiced_amount: str
    claimed_amount: str
    approved_amount: str | None
    settled_amount: str
    outstanding_amount: str
    days_outstanding: int | None
    ageing: str | None

    @classmethod
    def perform_extra_serialization(cls, mapping, obj):
        super().perform_extra_serialization(mapping, obj)
        policy = obj.policy
        mapping["number"] = claim_number(obj)
        mapping["patient"] = patient_summary(obj.patient)
        mapping["payer"] = payer_summary(policy.payer)
        mapping["administrator"] = payer_summary(policy.administrator)
        mapping["policy"] = str(policy.external_id)
        mapping["member_number"] = policy.member_number
        mapping["outstanding_amount"] = money(outstanding(obj))
        is_open = obj.status in OPEN_CLAIM and obj.submitted_on
        days = (today() - obj.submitted_on).days if is_open else None
        mapping["days_outstanding"] = days
        mapping["ageing"] = ageing_bucket(days) if is_open else None


def claim_number(claim):
    return f"CLM-{claim.pk:06d}"


def outstanding(claim):
    """What the payer still owes: the claim until decided, then the approval."""
    if claim.status not in OPEN_CLAIM:
        return Decimal(0)
    expected = claim.approved_amount
    if expected is None:
        expected = claim.claimed_amount
    return expected - claim.settled_amount


class ClaimRetrieveSpec(ClaimReadSpec):
    encounter: str | None
    account: str
    preauthorization: dict | None
    note: str | None
    items: list[dict]
    deductions: list[dict]
    documents: list[dict]
    submissions: list[dict]
    settlements: list[dict]
    events: list[dict]
    deducted_amount: str | None
    hospital_borne_amount: str | None
    patient_payable_amount: str | None

    @classmethod
    def perform_extra_serialization(cls, mapping, obj):
        super().perform_extra_serialization(mapping, obj)
        deductions = list(obj.deductions.filter(deleted=False).order_by("id"))
        mapping["encounter"] = str(obj.encounter.external_id) if obj.encounter else None
        mapping["account"] = str(obj.account.external_id)
        preauth = obj.preauthorization
        mapping["preauthorization"] = preauth and {
            "id": str(preauth.external_id),
            "status": preauth.status,
            "payer_reference": preauth.payer_reference,
        }
        mapping["items"] = [
            {
                "invoice": {
                    "id": str(item.invoice.external_id),
                    "number": item.invoice.number,
                    "status": item.invoice.status,
                },
                "invoice_total": money(item.invoice_total),
                "claimed_amount": money(item.claimed_amount),
                "approved_amount": money(item.approved_amount),
                "settled_amount": money(item.settled_amount),
            }
            for item in obj.items.filter(deleted=False)
            .select_related("invoice")
            .order_by("id")
        ]
        mapping["deductions"] = read_all(DeductionReadSpec, deductions)
        mapping["documents"] = read_all(
            DocumentReadSpec, obj.documents.select_related("file").order_by("id")
        )
        mapping["submissions"] = read_all(
            SubmissionReadSpec, obj.submissions.order_by("-version")
        )
        mapping["settlements"] = read_all(
            SettlementReadSpec, obj.settlements.order_by("-id")
        )
        mapping["events"] = read_all(EventReadSpec, obj.events.order_by("-id"))
        deducted = hospital = payable = None
        if obj.approved_amount is not None:
            deducted = obj.claimed_amount - obj.approved_amount
            hospital = sum(
                (d.amount for d in deductions if d.borne_by == BorneBy.hospital.value),
                Decimal(0),
            )
            payable = obj.invoiced_amount - obj.approved_amount - hospital
        mapping["deducted_amount"] = money(deducted)
        mapping["hospital_borne_amount"] = money(hospital)
        mapping["patient_payable_amount"] = money(payable)


# --- Requests from patients --------------------------------------------------


class PatientQuery(BaseModel):
    patient: UUID4


class PatientRequestWrite(StrictRequest):
    patient: UUID4
    facility: UUID4
    payer: UUID4 | None = None
    payer_name: Annotated[Text, StringConstraints(max_length=255)] | None = None
    member_number: Annotated[Text, StringConstraints(max_length=100)] | None = None
    policyholder_name: Annotated[Text, StringConstraints(max_length=255)] | None = None
    relationship: Relationship = Relationship.self
    valid_to: datetime.date | None = None
    planned_on: datetime.date | None = None
    reason: Annotated[Text, StringConstraints(max_length=500)] | None = None
    agreed: Literal[True]
    # A photo or PDF as base64: 5 MB is about 6.7 million letters.
    card: Annotated[str, StringConstraints(max_length=7_000_000)] | None = None


class NewPolicy(StrictRequest):
    payer: UUID4
    administrator: UUID4 | None = None
    member_number: Short
    policy_number: Short | None = None
    policyholder_name: Name | None = None
    relationship: Relationship
    valid_from: datetime.date
    valid_to: datetime.date
    sum_insured: PositiveMoney | None = None


class ApprovalDraft(StrictRequest):
    encounter: UUID4
    diagnosis: RequiredText
    procedure: Text | None = None
    requested_amount: PositiveMoney

    def with_policy(self, policy):
        return PreAuthWriteSpec(policy=policy, **self.model_dump())


Reply = Annotated[Text, StringConstraints(max_length=500)]


class AcceptRequest(StrictRequest):
    # Either a policy the hospital already has, or the checked details of a new one.
    policy: UUID4 | None = None
    new_policy: NewPolicy | None = None
    approval: ApprovalDraft | None = None
    reply: Reply | None = None

    @model_validator(mode="after")
    def check(self):
        if bool(self.policy) == bool(self.new_policy):
            raise ValueError("Choose a policy or enter a new one")
        return self


class RefuseRequest(StrictRequest):
    reply: Annotated[Reply, StringConstraints(min_length=1)]
