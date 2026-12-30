"""Income and unpaid bills, by the same rules CARE uses for a patient's account."""

from collections import defaultdict
from decimal import Decimal

from care.emr.models import ChargeItem, Invoice
from care.emr.models.account import Account
from care.emr.models.payment_reconciliation import PaymentReconciliation
from django.db.models import Case, F, Sum, When
from django.db.models.functions import Coalesce, TruncDate

from care_reports.activity import bounds, days_between

ZERO = Decimal(0)
# A draft is not yet a bill, and a cancelled one no longer is.
FINAL = ("issued", "balanced")
MOST_OWED = 10
MOST_SERVICES = 8


def bills(facility):
    return Invoice.objects.filter(facility=facility, status__in=FINAL).annotate(
        when=Coalesce("issue_date", "created_date")
    )


def payments(facility):
    return PaymentReconciliation.objects.filter(
        facility=facility, status="active", outcome="complete"
    ).annotate(
        when=Coalesce("payment_datetime", "created_date"),
        signed=Case(When(is_credit_note=True, then=-F("amount")), default=F("amount")),
    )


def money(facility, first, last):
    start, end = bounds(first, last)
    billed = bills(facility).filter(when__gte=start, when__lt=end)
    # "adjustment" only moves money between accounts of one patient.
    received = (
        payments(facility)
        .filter(when__gte=start, when__lt=end)
        .exclude(reconciliation_type="adjustment")
    )

    def total(rows, field):
        return rows.aggregate(total=Sum(field))["total"] or ZERO

    def by(rows, key, field):
        return dict(
            rows.values_list(key)
            .annotate(total=Sum(field))
            .order_by()
            .values_list(key, "total")
        )

    billed_total = total(billed, "total_gross")
    billed_on = by(billed.annotate(day=TruncDate("when")), "day", "total_gross")
    received_on = by(received.annotate(day=TruncDate("when")), "day", "signed")
    methods = by(received, "method", "signed")
    sources = by(received, "issuer_type", "signed")
    return {
        "totals": {
            "billed": billed_total,
            "collected": total(received, "signed"),
            "refunded": total(received.filter(is_credit_note=True), "amount"),
        },
        "days": [
            {
                "date": day,
                "billed": billed_on.get(day, ZERO),
                "collected": received_on.get(day, ZERO),
            }
            for day in days_between(first, last)
        ],
        "methods": largest_first(methods),
        "sources": largest_first(sources),
        "services": services(billed, billed_total),
        "now": now(facility),
    }


def largest_first(found):
    return [
        {"name": name, "amount": amount}
        for name, amount in sorted(found.items(), key=lambda pair: -pair[1])
        if amount
    ]


def services(billed, billed_total):
    """What the bills were for: the price-list group, or else the charge's own name."""
    found = dict(
        ChargeItem.objects.filter(paid_invoice__in=billed.values("pk"))
        .annotate(group=Coalesce("charge_item_definition__category__title", F("title")))
        .values_list("group")
        .annotate(total=Sum("total_price"))
        .order_by()
        .values_list("group", "total")
    )
    rows = largest_first(found)
    # The rest covers rounding, and bills whose charges were changed afterwards.
    rest = billed_total - sum(found.values(), ZERO)
    listed, others = rows[:MOST_SERVICES], rows[MOST_SERVICES:]
    rest += sum((row["amount"] for row in others), ZERO)
    return [*listed, {"name": None, "amount": rest}] if rest else listed


def now(facility):
    """What is owed at this moment, whatever dates were chosen."""
    balance = defaultdict(lambda: ZERO)
    for account, amount in (
        bills(facility)
        .values_list("account")
        .annotate(total=Sum("total_gross"))
        .order_by()
        .values_list("account", "total")
    ):
        balance[account] += amount
    for account, amount in (
        payments(facility)
        .values_list("account")
        .annotate(total=Sum("signed"))
        .order_by()
        .values_list("account", "total")
    ):
        balance[account] -= amount
    owed = {pk: amount for pk, amount in balance.items() if amount > 0}
    top = sorted(owed, key=lambda pk: -owed[pk])[:MOST_OWED]
    accounts = Account.objects.select_related("patient").in_bulk(top)
    return {
        "unpaid": sum(owed.values(), ZERO),
        "unpaid_accounts": len(owed),
        "advance": -sum((a for a in balance.values() if a < 0), ZERO),
        "not_billed": ChargeItem.objects.filter(
            facility=facility, status="billable"
        ).aggregate(total=Sum("total_price"))["total"]
        or ZERO,
        "most_owed": [
            {
                "account": str(accounts[pk].external_id),
                "patient": accounts[pk].patient.name,
                "amount": owed[pk],
            }
            for pk in top
        ],
    }
