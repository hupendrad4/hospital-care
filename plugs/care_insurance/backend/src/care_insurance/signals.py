"""Keep CARE's own billing screens from undoing what a claim depends on.

These run inside CARE's account lock, in the transaction that saves the row, so
the refusal also rolls back whatever CARE had already changed.
"""

from contextlib import contextmanager
from contextvars import ContextVar

from django.db.models.signals import pre_save
from django.dispatch import receiver
from rest_framework.exceptions import ValidationError

from care.emr.models.invoice import Invoice
from care.emr.models.payment_reconciliation import PaymentReconciliation
from care.emr.resources.invoice.spec import INVOICE_CANCELLED_STATUS

from .models import ClaimInvoice, SettlementAllocation

_reversing = ContextVar("care_insurance_reversing", default=False)

PROTECTED_PAYMENT_FIELDS = (
    "status",
    "outcome",
    "amount",
    "is_credit_note",
    "account_id",
    "target_invoice_id",
)


@contextmanager
def reversing_settlement():
    token = _reversing.set(True)
    try:
        yield
    finally:
        _reversing.reset(token)


@receiver(pre_save, sender=Invoice, dispatch_uid="care_insurance.invoice")
def keep_claimed_invoice(sender, instance, raw=False, **kwargs):
    if raw or not instance.pk or instance.status not in INVOICE_CANCELLED_STATUS:
        return
    if ClaimInvoice.objects.filter(invoice_id=instance.pk, active=True).exists():
        raise ValidationError(
            "This invoice is part of an insurance claim. Cancel the claim first."
        )


@receiver(pre_save, sender=PaymentReconciliation, dispatch_uid="care_insurance.payment")
def keep_settlement_payment(sender, instance, raw=False, **kwargs):
    if raw or not instance.pk or _reversing.get():
        return
    if not SettlementAllocation.objects.filter(payment_id=instance.pk).exists():
        return
    saved = (
        PaymentReconciliation.objects.filter(pk=instance.pk)
        .values(*PROTECTED_PAYMENT_FIELDS)
        .first()
    )
    if saved and any(
        saved[name] != getattr(instance, name) for name in PROTECTED_PAYMENT_FIELDS
    ):
        raise ValidationError(
            "This payment was posted by an insurance settlement. "
            "Reverse the settlement on the claim instead."
        )
