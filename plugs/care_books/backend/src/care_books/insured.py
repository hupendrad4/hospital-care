"""Which bills an insurer may pay. A patient must not pay what the insurer is asked for."""

from care.emr.models import ChargeItem
from django.apps import apps

CLAIMED = "claimed"
APPROVAL = "approval"


def state(invoice):
    """`claimed`: the insurer is asked to pay it. `approval`: that may still come."""
    if not apps.is_installed("care_insurance"):
        return ""
    from care_insurance.constants import (
        APPROVED,
        AWAITING_PAYER,
        OPEN_CLAIM,
    )
    from care_insurance.models import ClaimInvoice, PreAuthorization

    items = ClaimInvoice.objects.filter(invoice=invoice, active=True)
    status = items.values_list("claim__status", flat=True).first()
    if status:
        # After a refusal or the last payment, the rest is for the patient.
        return CLAIMED if status in {"draft", *OPEN_CLAIM} else ""
    visits = ChargeItem.objects.filter(
        paid_invoice=invoice, encounter__isnull=False
    ).values("encounter")
    asked = PreAuthorization.objects.filter(
        encounter__in=visits, status__in=AWAITING_PAYER | APPROVED
    )
    return APPROVAL if asked.exists() else ""
