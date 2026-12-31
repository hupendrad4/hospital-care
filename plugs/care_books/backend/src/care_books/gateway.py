"""Paying a bill online.

A link is made for what is still due on a bill. When the payment company says it was
paid, the payment is recorded in CARE like any other. The company is asked again each
time: neither the page the patient comes back to nor a message is believed by itself.

Money that arrived is never dropped. If the bill was paid another way meanwhile, it is
kept as an advance of the patient and marked, so that staff give it back.
"""

import logging
import re
import uuid
from datetime import timedelta
from decimal import Decimal

from care.emr.locks.billing import AccountLock
from care.emr.models import Invoice
from care.emr.models.payment_reconciliation import PaymentReconciliation
from care.emr.resources.account.sync_items import rebalance_account_task
from care.utils.rounding.rounding import care_round
from care.utils.time_util import care_now
from django.conf import settings
from django.db import DatabaseError, transaction
from django.db.models import F, Q, Sum
from rest_framework.exceptions import APIException, ValidationError

from care_books.books import Conflict
from care_books.cashfree import Cashfree, ProviderError
from care_books.models import OnlinePayment

logger = logging.getLogger(__name__)
OPEN = (OnlinePayment.NEW, OnlinePayment.OPEN)
# A link works this long. Then a new one is made for what is due by then.
WORKS = timedelta(hours=24)
# Money can still arrive a little after a link has stopped working.
WATCHED = timedelta(days=3)
# Someone pressing "check" again and again does not ask the company each time.
PAUSE = timedelta(seconds=3)
# How CARE names a payment that is neither cash, card nor cheque.
METHOD = "ddpo"


class Unavailable(APIException):
    status_code = 503
    default_code = "online_payment_unavailable"


def provider():
    return Cashfree()


def due(invoice):
    """What the bill page shows as due. Never more than CARE lets staff record."""
    if invoice.status != "issued" or invoice.is_refund:
        return Decimal(0)
    paid = PaymentReconciliation.objects.filter(
        target_invoice=invoice, status="active", outcome="complete"
    ).aggregate(t=Sum("amount"))["t"]
    return max(care_round(invoice.total_gross) - care_round(paid), Decimal(0))


def links_of(invoice):
    """Links of this bill whose money is not recorded yet, newest first."""
    return (
        OnlinePayment.objects.filter(invoice=invoice, payment__isnull=True)
        .exclude(status=OnlinePayment.FAILED)
        .order_by("-pk")[:3]
    )


def mobile(number):
    found = re.fullmatch(r"(?:\+?91)?([6-9]\d{9})", re.sub(r"[\s-]", "", number or ""))
    return found and found[1]


def site(path):
    """Only an address the internet can reach. Otherwise the company is asked instead."""
    domain = str(settings.CURRENT_DOMAIN).rstrip("/")
    return f"{domain}{path}" if path and domain.startswith("https://") else ""


def start(invoice, *, user=None, back=""):
    """A link to pay what is due. The network is only used between transactions."""
    company = provider()
    if not company.ready():
        raise Unavailable("Online payment is not set up")
    phone = mobile(invoice.patient.phone_number)
    if not phone:
        raise ValidationError(
            "The patient needs an Indian mobile number to pay online. "
            "Correct the number, or take the payment another way"
        )
    now = care_now()
    with transaction.atomic():
        invoice = Invoice.objects.select_for_update(no_key=True, of=("self",)).get(
            pk=invoice.pk
        )
        amount = due(invoice)
        if amount < 1:
            raise Conflict("Nothing is due on this bill")
        links = OnlinePayment.objects.filter(
            invoice=invoice, status__in=OPEN, expires_at__gt=now
        )
        same = links.filter(
            amount=amount, provider=company.name, is_test=company.is_test
        )
        if row := same.filter(status=OnlinePayment.OPEN).first():
            return row
        if links.filter(
            status=OnlinePayment.NEW, created_date__gt=now - timedelta(minutes=1)
        ).exists():
            raise Conflict("This is being prepared. Try again in a minute")
        old = list(links.filter(status=OnlinePayment.OPEN))
        row = OnlinePayment.objects.create(
            facility_id=invoice.facility_id,
            invoice=invoice,
            amount=amount,
            provider=company.name,
            is_test=company.is_test,
            link_id=f"hm-{uuid.uuid4().hex}",
            expires_at=now + WORKS,
            by_patient=user is None,
            created_by=user,
            updated_by=user,
        )
    # Two links that both work could both be paid.
    for other in old:
        close(other)
    try:
        url = company.create(
            link_id=row.link_id,
            amount=amount,
            phone=phone,
            # Not what the bill is for, and no name: the company need not know.
            purpose=f"Bill {invoice.number}"[:100],
            expires=row.expires_at,
            back=site(back),
            notify=site("/api/care_books/online/message/"),
        )
    except ProviderError as error:
        logger.warning("Online payment %s was not made: %s", row.link_id, error)
        # It stays "new": if the company made it after all, it is still watched.
        raise Unavailable(
            "The payment company did not answer. Try again, or pay another way"
        ) from error
    row.url, row.status = url, OnlinePayment.OPEN
    row.save(update_fields=["url", "status", "modified_date"])
    return row


def close(row):
    """Stops a link. If it was paid just before, that is found and recorded."""
    try:
        provider().cancel(row.link_id)
    except ProviderError as error:
        logger.info("Online payment %s not cancelled: %s", row.link_id, error)
    try:
        return settle(row)
    except (ProviderError, APIException, DatabaseError) as error:
        logger.warning("Online payment %s not checked: %s", row.link_id, error)
        return row


def settle(row):
    """Asks the company and records money that arrived. Safe to call many times."""
    if row.payment_id:
        return row
    if row.checked_at and care_now() - row.checked_at < PAUSE:
        return row
    company = provider()
    if (row.provider, row.is_test) != (company.name, company.is_test):
        # Made with other keys, which know nothing of this one.
        raise ProviderError("Made with another account")
    found = company.find(row.link_id)
    with transaction.atomic():
        row = OnlinePayment.objects.select_for_update(no_key=True, of=("self",)).get(
            pk=row.pk
        )
        if row.payment_id:
            return row
        row.checked_at = care_now()
        if found.paid > 0:
            record(row, found)
        elif found.status != "paid" and row.status != OnlinePayment.FAILED:
            row.status = found.status
        row.save()
    return row


def record(row, found):
    invoice = row.invoice
    account = invoice.account
    with AccountLock(account):
        # Staff can take a payment for the bill, or cancel it, at the same moment.
        invoice = Invoice.objects.select_for_update(no_key=True, of=("self",)).get(
            pk=invoice.pk
        )
        amount = care_round(found.paid)
        extra = amount > due(invoice)
        notes = [
            "TEST, no real money" if row.is_test else "",
            f"Online payment for bill {invoice.number}",
            "The bill was already paid or changed. Give this money back"
            if extra
            else "",
        ]
        payment = PaymentReconciliation.objects.create(
            facility_id=row.facility_id,
            account=account,
            target_invoice=None if extra else invoice,
            reconciliation_type="advance" if extra else "payment",
            status="active",
            outcome="complete",
            kind="online",
            issuer_type="patient",
            method=METHOD,
            payment_datetime=care_now(),
            amount=amount,
            tendered_amount=amount,
            returned_amount=0,
            reference_number=found.bank_reference or found.payment_id or row.link_id,
            note=". ".join(text for text in notes if text),
        )
        rebalance_account_task(account.pk)
    row.payment = payment
    row.is_extra = extra
    row.provider_payment = found.payment_id
    row.status = OnlinePayment.PAID
    row.paid_at = payment.payment_datetime


def watch():
    """Every few minutes: finds paid links, and stops those of bills paid otherwise."""
    now = care_now()
    company = provider()
    if not company.ready():
        return
    rows = (
        OnlinePayment.objects.filter(
            payment__isnull=True, provider=company.name, is_test=company.is_test
        )
        .filter(Q(status__in=OPEN) | Q(expires_at__gt=now - WATCHED))
        .exclude(status=OnlinePayment.FAILED)
        .select_related("invoice")
        .order_by(F("checked_at").asc(nulls_first=True))[:200]
    )
    for row in rows:
        try:
            if row.status == OnlinePayment.OPEN and due(row.invoice) != row.amount:
                close(row)
            else:
                settle(row)
        except (ProviderError, APIException, DatabaseError) as error:
            logger.warning("Online payment %s not checked: %s", row.link_id, error)
            OnlinePayment.objects.filter(pk=row.pk).update(checked_at=now)
            if row.expires_at < now - WATCHED:
                OnlinePayment.objects.filter(pk=row.pk, payment__isnull=True).update(
                    status=OnlinePayment.FAILED
                )
