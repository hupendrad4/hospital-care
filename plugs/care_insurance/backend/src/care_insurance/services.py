"""Every change to a pre-authorisation, claim or settlement goes through here.

Rules shared by all functions:

* Each runs in its own atomic block. CARE's exception handler answers a
  validation error without rolling the request back, so without the block the
  writes made before a refusal would be kept.
* Claims lock the CARE account first (as CARE's invoices and payments do), then
  the claim, then re-read before checking anything. A busy account gives 423.
"""

import datetime
from contextlib import contextmanager
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q, Sum
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.exceptions import PermissionDenied, ValidationError

from care.emr.locks.billing import AccountLock
from care.emr.models.encounter import Encounter
from care.emr.models.file_upload import FileUpload
from care.emr.models.invoice import Invoice
from care.emr.models.payment_reconciliation import PaymentReconciliation
from care.emr.resources.account.sync_items import rebalance_account_task
from care.emr.resources.invoice.spec import InvoiceStatusOptions
from care.emr.resources.payment_reconciliation.spec import (
    PaymentReconciliationIssuerTypeOptions,
    PaymentReconciliationKindOptions,
    PaymentReconciliationOutcomeOptions,
    PaymentReconciliationStatusOptions,
    PaymentReconciliationTypeOptions,
    PaymentReconciliationWriteSpec,
)
from care.security.authorization.base import AuthorizationController
from care.security.authorization.file_upload import file_authorizer
from care.utils.shortcuts import get_object_or_404
from care.utils.time_util import care_now

from .constants import (
    APPROVED,
    AWAITING_PAYER,
    CLAIM_TRANSITIONS,
    DEFAULT_CHECKLIST,
    PREAUTH_TRANSITIONS,
    DocumentStatus,
    PolicyStatus,
    Status,
)
from .models import (
    Claim,
    ClaimDeduction,
    ClaimDocument,
    ClaimInvoice,
    ClaimSubmission,
    InsuranceEvent,
    PatientPolicy,
    PreAuthorization,
    Settlement,
    SettlementAllocation,
)
from .signals import reversing_settlement
from .specs import money, today

ZERO = Decimal(0)


def total(values):
    return sum(values, ZERO)


def save_new(obj, user):
    obj.created_by = obj.updated_by = user
    obj.save()
    return obj


def log(target, action, user, *, before=None, note=None, data=None):
    field = {
        Claim: "claim",
        PreAuthorization: "preauthorization",
        PatientPolicy: "policy",
    }.get(type(target), "payer")
    return save_new(
        InsuranceEvent(
            facility=target.facility,
            action=action,
            from_status=before,
            to_status=getattr(target, "status", None),
            note=note,
            data=data or {},
            **{field: target},
        ),
        user,
    )


def check_transition(table, obj, action):
    if obj.status not in table[action]:
        name = action.replace("_", " ")
        msg = f"Cannot {name} while the status is {obj.status}"
        raise ValidationError(msg)


def check_not_future(value, label):
    if value > today():
        msg = f"{label} cannot be in the future"
        raise ValidationError(msg)


def check_policy(policy, encounter, fallback=None):
    """The policy must be active and cover the day the patient was admitted."""
    if policy.status != PolicyStatus.active.value:
        raise ValidationError("The policy is not active")
    day = fallback or today()
    start = encounter and (encounter.period or {}).get("start")
    if start and (parsed := parse_datetime(str(start))):
        day = timezone.localdate(parsed) if timezone.is_aware(parsed) else parsed.date()
    if not policy.valid_from <= day <= policy.valid_to:
        msg = f"The policy does not cover the admission date ({day})"
        raise ValidationError(msg)


# --- Pre-authorisation ------------------------------------------------------


@contextmanager
def locked_preauth(preauth, action):
    with transaction.atomic():
        # Lock the parent first so a request and its enhancements never race.
        root_id = preauth.parent_id or preauth.pk
        list(
            PreAuthorization.objects.select_for_update()
            .filter(pk__in={root_id, preauth.pk})
            .order_by("pk")
        )
        preauth = PreAuthorization.objects.select_related(
            "policy__payer", "policy__administrator", "encounter", "patient", "facility"
        ).get(pk=preauth.pk)
        check_transition(PREAUTH_TRANSITIONS, preauth, action)
        yield preauth


def create_preauth(facility, data, user):
    with transaction.atomic():
        policy = get_object_or_404(
            PatientPolicy, external_id=data.policy, facility=facility
        )
        encounter = get_object_or_404(
            Encounter, external_id=data.encounter, facility=facility
        )
        if encounter.patient_id != policy.patient_id:
            raise ValidationError("The policy belongs to another patient")
        if encounter.status in ("cancelled", "entered_in_error"):
            raise ValidationError("The encounter was cancelled")
        preauth = save_new(
            PreAuthorization(
                facility=facility,
                patient=policy.patient,
                encounter=encounter,
                policy=policy,
                diagnosis=data.diagnosis,
                procedure=data.procedure,
                requested_amount=data.requested_amount,
                note=data.note,
            ),
            user,
        )
        log(
            preauth,
            "create",
            user,
            data={"requested_amount": [None, money(preauth.requested_amount)]},
        )
        return preauth


def update_preauth(preauth, data, user):
    with locked_preauth(preauth, "update") as preauth:  # noqa: PLR1704
        changes = data.model_dump(exclude_unset=True)
        before = money(preauth.requested_amount)
        for name in ("diagnosis", "procedure", "requested_amount", "note"):
            if name in changes:
                setattr(preauth, name, changes[name])
        finish(preauth, user)
        log(
            preauth,
            "update",
            user,
            before=preauth.status,
            data={"requested_amount": [before, money(preauth.requested_amount)]},
        )
        return preauth


def finish(obj, user):
    obj.updated_by = user
    obj.save()


def move_preauth(preauth, action, status, user, note=None, **fields):
    """Change a pre-authorisation's status, with any fields the action sets."""
    with locked_preauth(preauth, action) as preauth:  # noqa: PLR1704
        before = preauth.status
        preauth.status = status
        for name, value in fields.items():
            setattr(preauth, name, value)
        finish(preauth, user)
        data = {name: str(value) for name, value in fields.items() if value is not None}
        log(preauth, action, user, before=before, note=note, data=data)
        return preauth


def submit_preauth(preauth, data, user):
    submitted_on = data.submitted_on or today()
    check_not_future(submitted_on, "Submission date")
    check_policy(preauth.policy, preauth.encounter)
    fields = {"submitted_on": submitted_on}
    if data.payer_reference:
        fields["payer_reference"] = data.payer_reference
    return move_preauth(
        preauth, "submit", Status.submitted.value, user, data.note, **fields
    )


def approve_preauth(preauth, data, user):
    if data.valid_until < today():
        raise ValidationError("The approval has already expired")
    # The requested amount is fixed once submitted, so this read is safe.
    if data.approved_amount > preauth.requested_amount:
        raise ValidationError("Approved amount is above the requested amount")
    full = data.approved_amount == preauth.requested_amount
    fields = {"approved_amount": data.approved_amount, "valid_until": data.valid_until}
    if data.reference:
        fields["payer_reference"] = data.reference
    status = Status.approved if full else Status.partially_approved
    return move_preauth(preauth, "approve", status.value, user, data.note, **fields)


def cancel_preauth(preauth, reason, user):
    with transaction.atomic():
        preauth = move_preauth(preauth, "cancel", Status.cancelled.value, user, reason)
        if preauth.claims.exclude(status=Status.cancelled.value).exists():
            raise ValidationError("A claim uses this pre-authorisation")
        for child in preauth.enhancements.all():
            if child.status in PREAUTH_TRANSITIONS["cancel"]:
                move_preauth(child, "cancel", Status.cancelled.value, user, reason)
        return preauth


def enhance_preauth(preauth, data, user):
    with locked_preauth(preauth, "enhance") as parent:
        if parent.parent_id:
            raise ValidationError("Request the enhancement on the original request")
        if parent.enhancements.filter(status__in={"draft", *AWAITING_PAYER}).exists():
            raise ValidationError("An enhancement request is already open")
        child = save_new(
            PreAuthorization(
                facility=parent.facility,
                patient=parent.patient,
                encounter=parent.encounter,
                policy=parent.policy,
                parent=parent,
                diagnosis=parent.diagnosis,
                procedure=parent.procedure,
                requested_amount=data.requested_amount,
                note=data.note,
            ),
            user,
        )
        change = {"requested_amount": [None, money(data.requested_amount)]}
        log(child, "create", user, note=data.note, data=change)
        log(parent, "enhance", user, before=parent.status, note=data.note, data=change)
        return parent


# --- Claims -----------------------------------------------------------------


@contextmanager
def locked_claim(claim, action=None):
    with transaction.atomic(), AccountLock(claim.account):
        claim = (
            Claim.objects.select_for_update(of=("self",))
            .select_related(
                "account",
                "encounter",
                "facility",
                "patient",
                "policy__payer",
                "policy__administrator",
                "preauthorization",
            )
            .get(pk=claim.pk)
        )
        if action:
            check_transition(CLAIM_TRANSITIONS, claim, action)
        yield claim


def paid_on_invoice(invoice):
    """Money CARE already counts against an invoice, net of credit notes."""
    paid = PaymentReconciliation.objects.filter(
        target_invoice=invoice,
        status=PaymentReconciliationStatusOptions.active.value,
        outcome=PaymentReconciliationOutcomeOptions.complete.value,
    )
    credited = paid.filter(is_credit_note=True).aggregate(x=Sum("amount"))["x"]
    payments = paid.filter(is_credit_note=False).aggregate(x=Sum("amount"))["x"]
    return (payments or ZERO) - (credited or ZERO)


def check_invoice(invoice, claimed, user):
    if invoice.status != InvoiceStatusOptions.issued.value or invoice.is_refund:
        raise ValidationError(
            "Only issued invoices that are not refunds can be claimed"
        )
    if invoice.locked and not AuthorizationController.call(
        "can_manage_locked_invoice_in_facility", user, invoice.facility
    ):
        raise PermissionDenied("Locked invoice permission denied")
    due = invoice.total_gross - paid_on_invoice(invoice)
    if claimed > due:
        msg = f"Claimed amount is above the invoice's outstanding amount ({money(due)})"
        raise ValidationError(msg)


def unique_items(items):
    amounts = {item.invoice: item for item in items}
    if len(amounts) != len(items):
        raise ValidationError("An invoice is listed more than once")
    return amounts


def set_items(claim, items, user):
    """Make the claim's lines match `items`, keeping one row per invoice."""
    wanted = unique_items(items)
    invoices = {
        invoice.external_id: invoice
        for invoice in Invoice.objects.select_related("facility").filter(
            external_id__in=wanted, account_id=claim.account_id
        )
    }
    if len(invoices) != len(wanted):
        raise ValidationError("All invoices must belong to the claim's account")
    current = {
        line.invoice_id: line for line in claim.items.filter(active=True, deleted=False)
    }
    # In the order given: payments are put on the lines in this order.
    for key, item in wanted.items():
        invoice, claimed = invoices[key], item.claimed_amount
        check_invoice(invoice, claimed, user)
        line = current.pop(invoice.pk, None) or ClaimInvoice(
            claim=claim, invoice=invoice, created_by=user
        )
        line.invoice_total = invoice.total_gross
        line.claimed_amount = claimed
        line.approved_amount = None
        try:
            with transaction.atomic():
                finish(line, user)
        except IntegrityError as e:
            msg = f"Invoice {invoice.number or invoice.external_id} is already claimed"
            raise ValidationError(msg) from e
    for line in current.values():
        line.active, line.deleted = False, True
        finish(line, user)
    sync_totals(claim)


def active_items(claim):
    return list(
        claim.items.filter(active=True, deleted=False)
        .select_related("invoice__facility")
        .order_by("id")
    )


def sync_totals(claim):
    lines = active_items(claim)
    claim.invoiced_amount = total(line.invoice_total for line in lines)
    claim.claimed_amount = total(line.claimed_amount for line in lines)
    claim.settled_amount = total(line.settled_amount for line in lines)
    decided = all(line.approved_amount is not None for line in lines)
    claim.approved_amount = (
        total(line.approved_amount for line in lines) if decided and lines else None
    )


def find_preauth(claim_policy, external_id):
    if external_id is None:
        return None
    preauth = get_object_or_404(
        # Locked so it cannot be cancelled while a claim is being linked.
        PreAuthorization.objects.select_for_update(of=("self",)).select_related(
            "encounter"
        ),
        external_id=external_id,
        facility=claim_policy.facility,
    )
    if preauth.parent_id:
        raise ValidationError("Link the original pre-authorisation")
    if preauth.policy_id != claim_policy.pk:
        raise ValidationError("The pre-authorisation is for another policy")
    if preauth.status not in APPROVED:
        raise ValidationError("The pre-authorisation is not approved")
    return preauth


def create_claim(facility, data, user):
    policy = get_object_or_404(
        PatientPolicy.objects.select_related("facility"),
        external_id=data.policy,
        facility=facility,
    )
    # Every invoice must be on this account; set_items checks that under the lock.
    first = get_object_or_404(
        Invoice.objects.select_related("account__primary_encounter"),
        external_id=data.items[0].invoice,
        facility=facility,
    )
    if first.patient_id != policy.patient_id:
        raise ValidationError("The policy belongs to another patient")
    with transaction.atomic(), AccountLock(first.account):
        preauth = find_preauth(policy, data.preauthorization)
        encounter = preauth.encounter if preauth else first.account.primary_encounter
        claim = save_new(
            Claim(
                facility=facility,
                patient=policy.patient,
                account=first.account,
                encounter=encounter,
                policy=policy,
                preauthorization=preauth,
                note=data.note,
            ),
            user,
        )
        set_items(claim, data.items, user)
        claim.save()
        for document_type, required in DEFAULT_CHECKLIST:
            save_new(
                ClaimDocument(
                    claim=claim, document_type=document_type.value, required=required
                ),
                user,
            )
        change = {"claimed_amount": [None, money(claim.claimed_amount)]}
        log(claim, "create", user, data=change)
        return claim


def update_claim(claim, data, user):
    with locked_claim(claim, "update") as claim:  # noqa: PLR1704
        before = money(claim.claimed_amount)
        if "note" in data.model_fields_set:
            claim.note = data.note
        if "preauthorization" in data.model_fields_set:
            claim.preauthorization = find_preauth(claim.policy, data.preauthorization)
            if claim.preauthorization:
                claim.encounter = claim.preauthorization.encounter
        if data.items:
            set_items(claim, data.items, user)
        finish(claim, user)
        log(
            claim,
            "update",
            user,
            before=claim.status,
            data={"claimed_amount": [before, money(claim.claimed_amount)]},
        )
        return claim


def policy_snapshot(policy):
    return {
        "payer": policy.payer.name,
        "administrator": policy.administrator and policy.administrator.name,
        "policy_number": policy.policy_number,
        "member_number": policy.member_number,
        "relationship": policy.relationship,
        "valid_from": policy.valid_from.isoformat(),
        "valid_to": policy.valid_to.isoformat(),
        "sum_insured": money(policy.sum_insured),
    }


def record_submission(claim, action, user, *, note, submitted_on=None):
    """Freeze the figures being sent and move the claim to submitted."""
    missing = (
        claim.documents.filter(required=True)
        .filter(
            Q(status=DocumentStatus.pending.value)
            | Q(status=DocumentStatus.received.value, file__isnull=True)
        )
        .count()
    )
    if missing:
        msg = f"{missing} required document(s) are still pending or have no file"
        raise ValidationError(msg)
    submitted_on = submitted_on or today()
    check_not_future(submitted_on, "Submission date")
    lines = active_items(claim)
    for line in lines:
        check_invoice(line.invoice, line.claimed_amount, user)
        if line.invoice_total != line.invoice.total_gross:
            raise ValidationError(
                "An invoice total has changed. Update the claim first"
            )
    billed = min(line.invoice.issue_date or line.invoice.created_date for line in lines)
    check_policy(claim.policy, claim.encounter, timezone.localdate(billed))
    last = claim.submissions.order_by("-version").first()
    version = last.version + 1 if last else 1
    save_new(
        ClaimSubmission(
            claim=claim,
            version=version,
            submitted_on=submitted_on,
            claimed_amount=claim.claimed_amount,
            snapshot={
                "policy": policy_snapshot(claim.policy),
                "items": [
                    {
                        "invoice": str(line.invoice.external_id),
                        "number": line.invoice.number,
                        "invoice_total": money(line.invoice_total),
                        "claimed_amount": money(line.claimed_amount),
                    }
                    for line in lines
                ],
            },
            note=note,
        ),
        user,
    )
    before = claim.status
    claim.status = Status.submitted.value
    # Ageing runs from the first submission, not from each reply.
    claim.submitted_on = claim.submitted_on or submitted_on
    finish(claim, user)
    log(
        claim,
        action,
        user,
        before=before,
        note=note,
        data={"version": version, "claimed_amount": money(claim.claimed_amount)},
    )
    return claim


def submit_claim(claim, data, user):
    with locked_claim(claim, "submit") as claim:  # noqa: PLR1704
        if data.payer_reference:
            claim.payer_reference = data.payer_reference
        return record_submission(
            claim, "submit", user, note=data.note, submitted_on=data.submitted_on
        )


def check_same_invoices(claim, items):
    known = {line.invoice.external_id for line in active_items(claim)}
    if set(unique_items(items)) != known:
        raise ValidationError("List every invoice on the claim, and no others")


def resend_claim(claim, action, data, user):
    """Answer a query, or resubmit after a rejection or partial approval."""
    with locked_claim(claim, action) as claim:  # noqa: PLR1704
        if claim.settled_amount:
            raise ValidationError("Reverse the settlements first")
        clear_decision(claim, user)
        if data.items:
            check_same_invoices(claim, data.items)
            set_items(claim, data.items, user)
        sync_totals(claim)
        return record_submission(claim, action, user, note=data.note)


def clear_decision(claim, user):
    claim.items.filter(active=True).update(approved_amount=None)
    claim.deductions.filter(deleted=False).update(deleted=True, updated_by=user)


def move_claim(claim, action, status, user, note):
    with locked_claim(claim, action) as claim:  # noqa: PLR1704
        before = claim.status
        claim.status = status
        finish(claim, user)
        log(claim, action, user, before=before, note=note)
        return claim


def decided_status(claim):
    if claim.settled_amount and claim.settled_amount == claim.approved_amount:
        return Status.settled.value
    if claim.settled_amount:
        return Status.partially_settled.value
    if claim.approved_amount == claim.claimed_amount:
        return Status.approved.value
    return Status.partially_approved.value


def decide_claim(claim, action, data, user):
    """Record an approval, or correct one already recorded."""
    with locked_claim(claim, action) as claim:  # noqa: PLR1704
        before, before_amount = claim.status, claim.approved_amount
        check_same_invoices(claim, data.items)
        wanted = unique_items(data.items)
        clear_decision(claim, user)
        for line in active_items(claim):
            approved = wanted[line.invoice.external_id].approved_amount
            if approved > line.claimed_amount:
                raise ValidationError("Approved amount is above the claimed amount")
            if approved < line.settled_amount:
                raise ValidationError(
                    "Approved amount is below what has already been settled"
                )
            line.approved_amount = approved
            finish(line, user)
        for row in data.deductions:
            save_new(
                ClaimDeduction(
                    claim=claim,
                    amount=row.amount,
                    reason=row.reason.value,
                    borne_by=row.borne_by.value,
                    note=row.note,
                ),
                user,
            )
        sync_totals(claim)
        if not claim.approved_amount:
            raise ValidationError("Nothing was approved. Record a rejection instead")
        short = claim.claimed_amount - claim.approved_amount
        if total(row.amount for row in data.deductions) != short:
            msg = f"Deductions must add up to {money(short)}, the amount not approved"
            raise ValidationError(msg)
        if data.payer_reference:
            claim.payer_reference = data.payer_reference
        claim.status = decided_status(claim)
        finish(claim, user)
        log(
            claim,
            action,
            user,
            before=before,
            note=getattr(data, "reason", None) or data.note,
            data={
                "approved_amount": [money(before_amount), money(claim.approved_amount)],
                "deductions": [row.model_dump(mode="json") for row in data.deductions],
            },
        )
        return claim


def cancel_claim(claim, reason, user):
    with locked_claim(claim, "cancel") as claim:  # noqa: PLR1704
        if claim.settled_amount:
            raise ValidationError("Reverse the settlements first")
        before = claim.status
        claim.status = Status.cancelled.value
        finish(claim, user)
        claim.items.filter(active=True).update(active=False, updated_by=user)
        log(claim, "cancel", user, before=before, note=reason)
        return claim


# --- Settlements ------------------------------------------------------------


def post_payment(line, amount, settlement, user):
    """Create the CARE payment through CARE's own write spec."""
    paid_at = timezone.make_aware(
        datetime.datetime.combine(settlement.payment_date, datetime.time.min)
    )
    payment = PaymentReconciliationWriteSpec(
        reconciliation_type=PaymentReconciliationTypeOptions.payment,
        status=PaymentReconciliationStatusOptions.active,
        kind=PaymentReconciliationKindOptions.deposit,
        issuer_type=PaymentReconciliationIssuerTypeOptions.insurer,
        outcome=PaymentReconciliationOutcomeOptions.complete,
        method=settlement.method,
        reference_number=settlement.reference_number,
        payment_datetime=paid_at,
        tendered_amount=amount,
        returned_amount=ZERO,
        target_invoice=line.invoice.external_id,
        account=settlement.claim.account.external_id,
        note=f"Insurance claim settlement: {settlement.claim.policy.payer.name}",
    ).de_serialize()
    payment.facility = settlement.claim.facility
    return save_new(payment, user)


def require_payment_permission(action, user, facility):
    if not AuthorizationController.call(
        f"can_{action}_payment_reconciliation_in_facility", user, facility
    ):
        msg = f"Cannot {action} payment reconciliation"
        raise PermissionDenied(msg)


def settle_claim(claim, data, user):
    require_payment_permission("write", user, claim.facility)
    check_not_future(data.payment_date, "Payment date")
    if not data.post_to_care and not data.note:
        raise ValidationError("Say why this settlement is not posted to CARE")
    with locked_claim(claim, "settle") as claim:  # noqa: PLR1704
        due = claim.approved_amount - claim.settled_amount
        if data.amount > due:
            msg = f"Settlement is above the approved amount still due ({money(due)})"
            raise ValidationError(msg)
        settlement = Settlement(
            claim=claim,
            amount=data.amount,
            reference_number=data.reference_number,
            payment_date=data.payment_date,
            method=data.method.value,
            posted_to_care=data.post_to_care,
            note=data.note,
        )
        try:
            with transaction.atomic():
                save_new(settlement, user)
        except IntegrityError as e:
            raise ValidationError(
                "A settlement with this reference is already recorded on the claim"
            ) from e
        remaining = data.amount
        for line in active_items(claim):
            amount = min(remaining, line.approved_amount - line.settled_amount)
            if amount <= 0:
                continue
            remaining -= amount
            allocate(settlement, line, amount, user)
        before = claim.status
        sync_totals(claim)
        claim.status = decided_status(claim)
        finish(claim, user)
        log(
            claim,
            "settle",
            user,
            before=before,
            note=data.note,
            data={
                "settlement": str(settlement.external_id),
                "amount": money(data.amount),
                "reference_number": data.reference_number,
                "posted_to_care": data.post_to_care,
            },
        )
        if data.post_to_care:
            rebalance_account_task(claim.account_id)
        return claim


def allocate(settlement, line, amount, user):
    payment = None
    if settlement.posted_to_care:
        invoice = line.invoice
        if invoice.status not in (
            InvoiceStatusOptions.issued.value,
            InvoiceStatusOptions.balanced.value,
        ):
            raise ValidationError("An invoice on this claim is no longer valid")
        due = invoice.total_gross - paid_on_invoice(invoice)
        if amount > due:
            msg = (
                f"CARE already shows payments on invoice {invoice.number or ''} that "
                f"leave only {money(due)} due. If this money is already recorded in "
                "CARE, record the settlement without posting it. Otherwise refund the "
                "patient with a credit note first."
            )
            raise ValidationError(msg)
        payment = post_payment(line, amount, settlement, user)
    line.settled_amount += amount
    finish(line, user)
    save_new(
        SettlementAllocation(
            settlement=settlement, item=line, amount=amount, payment=payment
        ),
        user,
    )


def reverse_settlement(claim, data, user):
    with locked_claim(claim, "reverse_settlement") as claim:  # noqa: PLR1704
        settlement = get_object_or_404(
            Settlement, external_id=data.settlement, claim=claim
        )
        if settlement.is_reversed:
            raise ValidationError("This settlement is already reversed")
        for row in settlement.allocations.select_related("item", "payment"):
            if row.payment:
                void_payment(row.payment, user, claim.facility)
            row.item.settled_amount -= row.amount
            finish(row.item, user)
        settlement.is_reversed = True
        settlement.reversal_reason = data.reason
        finish(settlement, user)
        before = claim.status
        sync_totals(claim)
        claim.status = decided_status(claim)
        finish(claim, user)
        log(
            claim,
            "reverse_settlement",
            user,
            before=before,
            note=data.reason,
            data={
                "settlement": str(settlement.external_id),
                "amount": money(settlement.amount),
                "reference_number": settlement.reference_number,
            },
        )
        rebalance_account_task(claim.account_id)
        return claim


def void_payment(payment, user, facility):
    """Same permission rule as CARE's cancel_payment_reconciliation."""
    free_period = datetime.timedelta(
        minutes=settings.PAYMENT_RECONCILIATION_FREE_CANCEL_PERIOD_MINUTES
    )
    recent = payment.created_date >= care_now() - free_period
    require_payment_permission("write" if recent else "destroy", user, facility)
    payment.status = PaymentReconciliationStatusOptions.entered_in_error.value
    payment.updated_by = user
    with reversing_settlement():
        payment.save(update_fields=["status", "updated_by", "modified_date"])


# --- Documents --------------------------------------------------------------


def check_documents_open(claim):
    if claim.status == Status.cancelled.value:
        raise ValidationError("The claim is cancelled")


def add_document(claim, data, user):
    with locked_claim(claim) as claim:  # noqa: PLR1704
        check_documents_open(claim)
        save_new(
            ClaimDocument(
                claim=claim,
                document_type=data.document_type.value,
                title=data.title,
                required=data.required,
            ),
            user,
        )
        log(
            claim,
            "add_document",
            user,
            before=claim.status,
            data={"document_type": data.document_type.value},
        )
        return claim


def find_file(claim, external_id, user):
    """A completed CARE upload on the claim's own patient or encounter."""
    file = get_object_or_404(FileUpload, external_id=external_id)
    owners = {("patient", str(claim.patient.external_id))}
    if claim.encounter:
        owners.add(("encounter", str(claim.encounter.external_id)))
    if (file.file_type, file.associating_id) not in owners:
        raise ValidationError("The file does not belong to this patient or encounter")
    if not file.upload_completed or file.is_archived:
        raise ValidationError("The file is not available")
    file_authorizer(user, file.file_type, file.associating_id, "read")
    return file


def update_document(claim, data, user):
    with locked_claim(claim) as claim:  # noqa: PLR1704
        check_documents_open(claim)
        document = get_object_or_404(
            ClaimDocument, external_id=data.document, claim=claim
        )
        change = {"status": [document.status, data.status.value]}
        document.status = data.status.value
        if "file" in data.model_fields_set:
            document.file = data.file and find_file(claim, data.file, user)
            change["file"] = data.file and str(data.file)
        if document.status == DocumentStatus.received.value and not document.file:
            raise ValidationError("Upload the file before marking this as received")
        if "note" in data.model_fields_set:
            document.note = data.note
        finish(document, user)
        log(
            claim,
            "update_document",
            user,
            before=claim.status,
            note=data.note,
            data={"document_type": document.document_type, **change},
        )
        return claim
