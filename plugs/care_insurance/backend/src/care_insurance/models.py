from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower

from care.emr.models import EMRBaseModel


def money(**kwargs):
    # Same shape as CARE's billing models.
    return models.DecimalField(max_digits=20, decimal_places=6, **kwargs)


class AppendOnlyModel(EMRBaseModel):
    """Rows that record history: they can be added but not changed."""

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("This record is append-only")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("This record is append-only")


class Payer(EMRBaseModel):
    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    name = models.CharField(max_length=255)
    payer_type = models.CharField(max_length=50)
    code = models.CharField(max_length=100, null=True, blank=True)
    contact_name = models.CharField(max_length=255, null=True, blank=True)
    phone_number = models.CharField(max_length=20, null=True, blank=True)
    email = models.EmailField(null=True, blank=True)
    address = models.TextField(null=True, blank=True)
    note = models.TextField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                "facility",
                Lower("name"),
                condition=Q(deleted=False),
                name="insurance_payer_unique_name",
            )
        ]


class PatientPolicy(EMRBaseModel):
    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    patient = models.ForeignKey(
        "emr.Patient", on_delete=models.PROTECT, related_name="insurance_policies"
    )
    payer = models.ForeignKey(Payer, on_delete=models.PROTECT, related_name="policies")
    administrator = models.ForeignKey(
        Payer,
        on_delete=models.PROTECT,
        related_name="administered_policies",
        null=True,
        blank=True,
    )
    policy_number = models.CharField(max_length=100, null=True, blank=True)
    member_number = models.CharField(max_length=100)
    policyholder_name = models.CharField(max_length=255, null=True, blank=True)
    relationship = models.CharField(max_length=50)
    valid_from = models.DateField()
    valid_to = models.DateField()
    sum_insured = money(null=True, blank=True)
    status = models.CharField(max_length=50, default="active")
    note = models.TextField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(valid_to__gte=F("valid_from")),
                name="insurance_policy_dates_ordered",
            ),
        ]


class PreAuthorization(EMRBaseModel):
    """A request to a payer. An enhancement is a child request for more money."""

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    patient = models.ForeignKey(
        "emr.Patient",
        on_delete=models.PROTECT,
        related_name="insurance_preauthorizations",
    )
    encounter = models.ForeignKey(
        "emr.Encounter",
        on_delete=models.PROTECT,
        related_name="insurance_preauthorizations",
    )
    policy = models.ForeignKey(
        PatientPolicy, on_delete=models.PROTECT, related_name="preauthorizations"
    )
    parent = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="enhancements",
        null=True,
        blank=True,
    )
    status = models.CharField(max_length=50, default="draft")
    diagnosis = models.TextField()
    procedure = models.TextField(null=True, blank=True)
    requested_amount = money()
    approved_amount = money(null=True, blank=True)
    payer_reference = models.CharField(max_length=255, null=True, blank=True)
    submitted_on = models.DateField(null=True, blank=True)
    valid_until = models.DateField(null=True, blank=True)
    note = models.TextField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(requested_amount__gt=0),
                name="insurance_preauth_requested_positive",
            ),
            models.CheckConstraint(
                condition=Q(approved_amount__isnull=True)
                | Q(approved_amount__gt=0, approved_amount__lte=F("requested_amount")),
                name="insurance_preauth_approved_within_requested",
            ),
        ]


class Claim(EMRBaseModel):
    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    patient = models.ForeignKey(
        "emr.Patient", on_delete=models.PROTECT, related_name="insurance_claims"
    )
    account = models.ForeignKey(
        "emr.Account", on_delete=models.PROTECT, related_name="insurance_claims"
    )
    encounter = models.ForeignKey(
        "emr.Encounter",
        on_delete=models.PROTECT,
        related_name="insurance_claims",
        null=True,
        blank=True,
    )
    policy = models.ForeignKey(
        PatientPolicy, on_delete=models.PROTECT, related_name="claims"
    )
    preauthorization = models.ForeignKey(
        PreAuthorization,
        on_delete=models.PROTECT,
        related_name="claims",
        null=True,
        blank=True,
    )
    status = models.CharField(max_length=50, default="draft")
    payer_reference = models.CharField(max_length=255, null=True, blank=True)
    submitted_on = models.DateField(null=True, blank=True)
    note = models.TextField(null=True, blank=True)
    # Totals of the claim's lines, kept here so the database can bound them.
    invoiced_amount = money(default=0)
    claimed_amount = money(default=0)
    approved_amount = money(null=True, blank=True)
    settled_amount = money(default=0)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(claimed_amount__gte=0)
                & Q(claimed_amount__lte=F("invoiced_amount")),
                name="insurance_claim_claimed_within_invoiced",
            ),
            models.CheckConstraint(
                condition=Q(approved_amount__isnull=True)
                | Q(approved_amount__gt=0, approved_amount__lte=F("claimed_amount")),
                name="insurance_claim_approved_within_claimed",
            ),
            models.CheckConstraint(
                condition=Q(settled_amount=0)
                | Q(settled_amount__gt=0, settled_amount__lte=F("approved_amount")),
                name="insurance_claim_settled_within_approved",
            ),
        ]


class ClaimInvoice(EMRBaseModel):
    claim = models.ForeignKey(Claim, on_delete=models.PROTECT, related_name="items")
    invoice = models.ForeignKey(
        "emr.Invoice", on_delete=models.PROTECT, related_name="insurance_claim_items"
    )
    # Cleared when the claim is cancelled or the line removed, freeing the invoice.
    active = models.BooleanField(default=True)
    invoice_total = money()
    claimed_amount = money()
    approved_amount = money(null=True, blank=True)
    settled_amount = money(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["invoice"],
                condition=Q(active=True),
                name="insurance_one_active_claim_per_invoice",
            ),
            models.CheckConstraint(
                condition=Q(claimed_amount__gt=0)
                & Q(claimed_amount__lte=F("invoice_total")),
                name="insurance_item_claimed_within_invoice",
            ),
            models.CheckConstraint(
                condition=Q(approved_amount__isnull=True)
                | Q(approved_amount__gte=0, approved_amount__lte=F("claimed_amount")),
                name="insurance_item_approved_within_claimed",
            ),
            models.CheckConstraint(
                condition=Q(settled_amount=0)
                | Q(settled_amount__gt=0, settled_amount__lte=F("approved_amount")),
                name="insurance_item_settled_within_approved",
            ),
        ]


class ClaimDeduction(EMRBaseModel):
    """Why the payer approved less than was claimed."""

    claim = models.ForeignKey(
        Claim, on_delete=models.PROTECT, related_name="deductions"
    )
    amount = money()
    reason = models.CharField(max_length=50)
    borne_by = models.CharField(max_length=20, default="patient")
    note = models.TextField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="insurance_deduction_positive"
            )
        ]


class ClaimSubmission(AppendOnlyModel):
    """The exact figures sent each time a claim was marked submitted."""

    claim = models.ForeignKey(
        Claim, on_delete=models.PROTECT, related_name="submissions"
    )
    version = models.PositiveIntegerField()
    submitted_on = models.DateField()
    claimed_amount = money()
    snapshot = models.JSONField(default=dict)
    note = models.TextField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["claim", "version"], name="insurance_submission_version"
            )
        ]


class ClaimDocument(EMRBaseModel):
    claim = models.ForeignKey(Claim, on_delete=models.PROTECT, related_name="documents")
    document_type = models.CharField(max_length=50)
    title = models.CharField(max_length=255, null=True, blank=True)
    required = models.BooleanField(default=False)
    status = models.CharField(max_length=50, default="pending")
    file = models.ForeignKey(
        "emr.FileUpload",
        on_delete=models.PROTECT,
        related_name="insurance_documents",
        null=True,
        blank=True,
    )
    note = models.TextField(null=True, blank=True)


class Settlement(EMRBaseModel):
    """Money received from the payer for one claim."""

    claim = models.ForeignKey(
        Claim, on_delete=models.PROTECT, related_name="settlements"
    )
    amount = money()
    reference_number = models.CharField(max_length=255)
    payment_date = models.DateField()
    method = models.CharField(max_length=50)
    posted_to_care = models.BooleanField(default=True)
    note = models.TextField(null=True, blank=True)
    is_reversed = models.BooleanField(default=False)
    reversal_reason = models.TextField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0), name="insurance_settlement_positive"
            ),
            models.UniqueConstraint(
                "claim",
                Lower("reference_number"),
                condition=Q(is_reversed=False),
                name="insurance_settlement_reference_once",
            ),
        ]


class SettlementAllocation(EMRBaseModel):
    """The part of a settlement for one invoice, and the CARE payment it made."""

    settlement = models.ForeignKey(
        Settlement, on_delete=models.PROTECT, related_name="allocations"
    )
    item = models.ForeignKey(
        ClaimInvoice, on_delete=models.PROTECT, related_name="allocations"
    )
    amount = money()
    payment = models.OneToOneField(
        "emr.PaymentReconciliation",
        on_delete=models.PROTECT,
        related_name="insurance_allocation",
        null=True,
        blank=True,
    )


class InsuranceEvent(AppendOnlyModel):
    """Audit trail. `data` holds `[before, after]` for each changed field."""

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    claim = models.ForeignKey(
        Claim, on_delete=models.PROTECT, related_name="events", null=True, blank=True
    )
    preauthorization = models.ForeignKey(
        PreAuthorization,
        on_delete=models.PROTECT,
        related_name="events",
        null=True,
        blank=True,
    )
    policy = models.ForeignKey(
        PatientPolicy,
        on_delete=models.PROTECT,
        related_name="events",
        null=True,
        blank=True,
    )
    payer = models.ForeignKey(
        Payer, on_delete=models.PROTECT, related_name="events", null=True, blank=True
    )
    action = models.CharField(max_length=50)
    from_status = models.CharField(max_length=50, null=True, blank=True)
    to_status = models.CharField(max_length=50, null=True, blank=True)
    note = models.TextField(null=True, blank=True)
    data = models.JSONField(default=dict)


class InsuranceRequest(EMRBaseModel):
    """What a patient sent from their own account. Nobody has checked it yet.

    When staff accept it they enter the checked policy, which is its own record.
    """

    NEW, ACCEPTED = "new", "accepted"
    REFUSED, WITHDRAWN = "refused", "withdrawn"

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    patient = models.ForeignKey(
        "emr.Patient", on_delete=models.PROTECT, related_name="insurance_requests"
    )
    status = models.CharField(max_length=20, default=NEW, db_index=True)
    # The payer chosen from the hospital's list, or the name the patient typed.
    payer = models.ForeignKey(
        Payer, on_delete=models.PROTECT, related_name="+", null=True, blank=True
    )
    payer_name = models.CharField(max_length=255, blank=True, default="")
    member_number = models.CharField(max_length=100, blank=True, default="")
    policyholder_name = models.CharField(max_length=255, blank=True, default="")
    relationship = models.CharField(max_length=50, default="self")
    valid_to = models.DateField(null=True, blank=True)
    # When the patient expects to come, if not already in the hospital.
    planned_on = models.DateField(null=True, blank=True)
    reason = models.CharField(max_length=500, blank=True, default="")
    # When the patient agreed that the hospital may share this with the insurer.
    agreed_at = models.DateTimeField()
    card = models.ForeignKey(
        "emr.FileUpload",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
    )
    # What the hospital answered. The patient reads it.
    reply = models.CharField(max_length=500, blank=True, default="")
    decided_at = models.DateTimeField(null=True, blank=True)
    policy = models.ForeignKey(
        PatientPolicy,
        on_delete=models.PROTECT,
        related_name="requests",
        null=True,
        blank=True,
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=~Q(status="accepted") | Q(policy__isnull=False),
                name="insurance_request_accepted_has_policy",
            )
        ]
