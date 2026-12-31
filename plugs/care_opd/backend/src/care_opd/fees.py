"""The doctor's fee, taken at the reception before the patient joins the queue.

CARE adds the fee to a booking. Here it is billed and paid in one step, with CARE's own
bills and payments, so the accounts, the cash count and the reports all see it.

The accounts add-on (care_books) is optional. With it, the hospital's UPI ID and its
payment company are used too.
"""

from decimal import Decimal

from care.emr.locks.billing import AccountLock, InvoiceCreateLock
from care.emr.models import ChargeItem, Invoice
from care.emr.models.payment_reconciliation import PaymentReconciliation
from care.emr.resources.account.sync_items import rebalance_account_task
from care.emr.resources.charge_item.spec import ChargeItemStatusOptions
from care.emr.resources.invoice.charge_item_ownership import (
    validate_charge_item_ownership,
    validate_invoice_charge_items,
)
from care.emr.resources.invoice.default_expression_evaluator import (
    evaluate_invoice_identifier_default_expression,
)
from care.emr.resources.invoice.spec import InvoiceStatusOptions
from care.emr.resources.invoice.sync_items import sync_invoice_items
from care.utils.rounding.rounding import care_round
from care.utils.time_util import care_now
from django.apps import apps
from django.conf import settings
from django.db.models import Case, F, Sum, When
from rest_framework.exceptions import ValidationError

from care_opd.opd import Conflict

NONE, DUE, PAID = "none", "due", "paid"
BILLABLE = ChargeItemStatusOptions.billable.value
BILLED = ChargeItemStatusOptions.billed.value
SETTLED = ChargeItemStatusOptions.paid.value
DRAFT = InvoiceStatusOptions.draft.value
ISSUED = InvoiceStatusOptions.issued.value
BALANCED = InvoiceStatusOptions.balanced.value
# How CARE names money that is neither cash, card nor cheque.
METHODS = {"cash": "cash", "upi": "ddpo"}


def paid_on(invoices):
    """What was paid on each bill so far, less what was given back."""
    signed = Case(When(is_credit_note=True, then=-F("amount")), default=F("amount"))
    rows = PaymentReconciliation.objects.filter(
        target_invoice__in=invoices, status="active", outcome="complete"
    )
    return {
        row["target_invoice"]: row["total"] or Decimal(0)
        for row in rows.order_by().values("target_invoice").annotate(total=Sum(signed))
    }


def bill_total(amount):
    """Rounded as CARE rounds a bill, so what is asked is what the bill will say."""
    return care_round(
        care_round(amount),
        precision=settings.INVOICE_FINAL_AMOUNT_PRECISION,
        care_method=settings.INVOICE_FINAL_AMOUNT_ROUNDING_METHOD,
    )


def fees_of(bookings):
    """{booking id: (state, amount)}. One question to the database for the whole list."""
    paid = paid_on(
        {
            b.charge_item.paid_invoice_id
            for b in bookings
            if b.charge_item
            and b.charge_item.paid_invoice
            and b.charge_item.paid_invoice.status == ISSUED
        }
    )
    return {b.pk: _fee(b.charge_item, paid) for b in bookings}


def _fee(item, paid):
    if not item or item.status not in (BILLABLE, BILLED, SETTLED):
        return NONE, Decimal(0)
    bill = item.paid_invoice
    amount = bill_total(item.total_price or 0)
    if amount <= 0:
        return NONE, Decimal(0)
    if item.status == SETTLED or (bill and bill.status == BALANCED):
        return PAID, amount
    if bill and bill.status == ISSUED:
        # The whole bill: other things can be on it too.
        left = max(care_round(bill.total_gross) - paid.get(bill.pk, 0), Decimal(0))
        return (DUE, left) if left else (PAID, amount)
    return DUE, amount


def fee_of(booking):
    return fees_of([booking])[booking.pk]


def bill_for(booking, user):
    """The issued bill with this fee on it. Needs the account's lock."""
    item = ChargeItem.objects.select_for_update(of=("self",)).get(
        pk=booking.charge_item_id
    )
    if item.status == BILLED:
        bill = item.paid_invoice
        if bill.status == DRAFT and bill.charge_items != [item.pk]:
            raise ValidationError(
                "This fee is on a bill that is not finished. Finish it in Billing"
            )
    elif item.status == BILLABLE:
        facility = item.facility
        with InvoiceCreateLock(facility):
            bill = Invoice.objects.create(
                facility=facility,
                patient=item.patient,
                account=item.account,
                title="OPD",
                status=DRAFT,
                charge_items=[item.pk],
                number=evaluate_invoice_identifier_default_expression(facility),
                created_by=user,
                updated_by=user,
            )
        validate_charge_item_ownership([item], bill)
        ChargeItem.objects.filter(pk=item.pk).update(status=BILLED, paid_invoice=bill)
    else:
        raise Conflict
    if bill.status == DRAFT:
        validate_invoice_charge_items(bill)
        sync_invoice_items(bill)
        bill.status = ISSUED
        bill.issue_date = care_now()
        bill.updated_by = user
        bill.save()
    return bill


def settle_bill(bill, user):
    """Marks a fully paid bill as done, as CARE's own payment screen does."""
    if bill.status != ISSUED:
        return
    if care_round(bill.total_gross) > paid_on([bill.pk]).get(bill.pk, 0):
        return
    ChargeItem.objects.filter(
        paid_invoice=bill, status=BILLED, pk__in=bill.charge_items
    ).update(status=SETTLED, paid_on=care_now())
    # The bill keeps its own copy of what is on it.
    sync_invoice_items(bill)
    bill.status = BALANCED
    bill.updated_by = user or bill.updated_by
    bill.save()


def take(booking, *, method, amount, reference, user):
    """Records money in hand. False when the fee was already paid. Needs a transaction."""
    item = booking.charge_item
    if not item:
        raise ValidationError("This visit has no fee")
    with AccountLock(item.account):
        booking.charge_item.refresh_from_db()
        state, due = fee_of(booking)
        if state == PAID:
            settled = booking.charge_item.paid_invoice
            if settled:
                settle_bill(settled, user)
            return False
        if state != DUE or care_round(amount) != due:
            # The price was changed, or part of it was paid at another counter.
            raise Conflict
        bill = bill_for(booking, user)
        PaymentReconciliation.objects.create(
            facility=bill.facility,
            account=bill.account,
            target_invoice=bill,
            reconciliation_type="payment",
            status="active",
            outcome="complete",
            kind="deposit",
            issuer_type="patient",
            method=METHODS[method],
            payment_datetime=care_now(),
            amount=due,
            tendered_amount=due,
            returned_amount=0,
            reference_number=reference or None,
            note="UPI, seen by the reception" if method == "upi" else None,
            created_by=user,
            updated_by=user,
        )
        settle_bill(bill, user)
        rebalance_account_task(bill.account_id)
    return True


def issue(booking, user):
    """The payment company needs a bill before it can ask for the money."""
    with AccountLock(booking.charge_item.account):
        bill = bill_for(booking, user)
        rebalance_account_task(bill.account_id)
    return bill


def stop_links(bill_id):
    """Paid at the counter: a code that is still open could be paid a second time."""
    links = company()
    if links and bill_id:
        for link in links.links_of(bill_id):
            links.close(link)


def close_if_paid(booking, user):
    """After the payment company said that money arrived."""
    booking.charge_item.refresh_from_db()
    if fee_of(booking)[0] != PAID:
        return False
    bill = booking.charge_item.paid_invoice
    if bill and bill.status == ISSUED:
        with AccountLock(bill.account):
            bill.refresh_from_db()
            settle_bill(bill, user)
            rebalance_account_task(bill.account_id)
    return True


def upi_of(facility):
    """Where money for this hospital goes, or None."""
    if not apps.is_installed("care_books"):
        return None
    from care_books.books import books_of

    books = books_of(facility)
    if not books.upi_id:
        return None
    return {"id": books.upi_id, "name": books.upi_name or facility.name}


def company():
    """The payment company, or None when it is not set up."""
    if not apps.is_installed("care_books"):
        return None
    from care_books import gateway

    return gateway if gateway.provider().ready() else None
