"""The rules of the books: what came in, what went out, and what cash should be there.

Money counts on the day it moved. A bill that is not paid yet is shown on its own and
is not taken off the money left.
"""

from collections import defaultdict
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from care.utils.time_util import care_now
from care_reports.activity import bounds, days_between
from care_reports.money import payments as care_payments
from django.db import IntegrityError, transaction
from django.db.models import DecimalField, F, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce, TruncDate
from django.utils.timezone import localdate
from rest_framework.exceptions import APIException

from care_books.models import BankMove, Books, CashCount, Expense, ExpensePayment

ZERO = Decimal(0)
DAY = timedelta(days=1)
# CARE's codes are in emr/resources/payment_reconciliation/spec.py. Only this one is
# notes and coins: "cchk" and "chck" are cheques, "cdac" and "ddpo" go to the bank.
CARE_CASH = "cash"


class Conflict(APIException):
    status_code = 409
    default_code = "conflict"
    default_detail = "The accounts have changed. Look at them again"


def paise(value):
    return Decimal(value).quantize(Decimal("0.01"), ROUND_HALF_UP)


# --- Income, by the rules of the Reports page ---------------------------------


def received(facility, first, last):
    """The rows behind "collected" on the Reports page. Refunds are `signed` minus."""
    start, end = bounds(first, last)
    return (
        care_payments(facility)
        .filter(when__gte=start, when__lt=end)
        # Moves money between accounts of one patient; nothing came in.
        .exclude(reconciliation_type="adjustment")
    )


def collected(facility, first, last):
    return received(facility, first, last).aggregate(t=Sum("signed"))["t"] or ZERO


# --- The lock and the open day -----------------------------------------------


def books_of(facility):
    return Books.objects.filter(facility=facility).first() or Books(facility=facility)


def lock_books(facility):
    """One step at a time in each hospital. Always the first lock taken."""
    if not Books.objects.filter(facility=facility).exists():
        try:
            with transaction.atomic():
                Books.objects.create(facility=facility)
        except IntegrityError:
            pass  # Someone else created it at the same moment.
    return Books.objects.select_for_update(no_key=True, of=("self",)).get(
        facility=facility
    )


def counts(facility):
    return CashCount.objects.filter(facility=facility).exclude(
        status=CashCount.REOPENED
    )


def last_count(facility):
    return counts(facility).order_by("-last").first()


def cash_day(facility, day):
    """The day a cash entry goes to: its own, or the first one that is still open."""
    closed = last_count(facility)
    if not closed or day > closed.last:
        return day
    # Cash from before the book began is already part of its opening amount.
    if day < books_of(facility).cash_start:
        return day
    return closed.last + DAY


def cancel_movement(entry, user, reason):
    """Needs the lock. A closed day keeps its cash; the money comes back later."""
    entry.cancelled_at = care_now()
    entry.cancelled_by = entry.updated_by = user
    entry.cancel_reason = reason
    if entry.is_cash:
        back = cash_day(entry.facility, entry.date)
        if back != entry.date:
            entry.reversed_on = back
    entry.save()


# --- What moved ----------------------------------------------------------------

# A cancelled entry only stays in the books if it was already in a closed day.
STANDS = Q(cancelled_at__isnull=True) | Q(reversed_on__isnull=False)


def moved(queryset, first, last, *keys):
    """Money out by `keys`, less what was cancelled in these dates from closed days."""
    found = defaultdict(lambda: ZERO)
    for day, sign, rows in (
        ("date", 1, queryset.filter(STANDS)),
        ("reversed_on", -1, queryset),
    ):
        names = [day if key == "day" else key for key in keys]
        for *key, total in (
            rows.filter(**{f"{day}__range": (first, last)})
            .order_by()
            .values_list(*names)
            .annotate(total=Sum("amount"))
        ):
            found[tuple(key)] += sign * total
    return found


def moved_total(queryset, first, last):
    return sum(moved(queryset, first, last, "facility").values(), ZERO)


def cash_book(books, last):
    """What the books say about cash, from the last count to the end of `last`."""
    facility, before = books.facility, last_count(books.facility)
    first = before.last + DAY if before else books.cash_start
    start, _ = bounds(first, last)
    # One query, so a payment saved at this moment is in both figures or in neither.
    cash = received(facility, books.cash_start, last).filter(method=CARE_CASH)
    care = cash.aggregate(
        total=Sum("signed"),
        period=Sum("signed", filter=Q(when__gte=start)),
        refunds=Sum("amount", filter=Q(when__gte=start, is_credit_note=True)),
    )
    total, period = care["total"] or ZERO, care["period"] or ZERO
    opening = before.counted if before else books.opening_cash
    # Payments CARE added or changed in days already closed, on a line of their own.
    # Usually the count was before midnight and this money came after it. If it was
    # already counted then, that count was over and this one is short by as much.
    late = total - period - (before.care_total if before else ZERO)
    spent = moved_total(
        ExpensePayment.objects.filter(facility=facility, method=ExpensePayment.CASH),
        first,
        last,
    )
    bank = moved(BankMove.objects.filter(facility=facility), first, last, "kind")
    to_bank, from_bank = bank[(BankMove.TO_BANK,)], bank[(BankMove.FROM_BANK,)]
    return {
        "first": first,
        "last": last,
        "opening": opening,
        "received": period,
        "refunds": care["refunds"] or ZERO,
        "late": late,
        "spent": spent,
        "to_bank": to_bank,
        "from_bank": from_bank,
        "expected": paise(opening + period + late - spent - to_bank + from_bank),
        "care_total": total,
    }


def changed_since(facility, closings):
    """How much CARE's cash for each closed period differs from its snapshot now."""
    if not closings:
        return {}
    first = min(c.first for c in closings)
    last = max(c.last for c in closings)
    days = dict(
        received(facility, first, last)
        .filter(method=CARE_CASH)
        .annotate(day=TruncDate("when"))
        .order_by()
        .values_list("day")
        .annotate(total=Sum("signed"))
    )
    return {
        c.pk: sum(
            (amount for day, amount in days.items() if c.first <= day <= c.last), ZERO
        )
        - c.received
        for c in closings
    }


# --- Expenses --------------------------------------------------------------------


def expenses(facility):
    """With `paid`: what has been paid on each and not been cancelled."""
    money = DecimalField(max_digits=14, decimal_places=2)
    paid = (
        ExpensePayment.objects.filter(expense=OuterRef("pk"), cancelled_at__isnull=True)
        .order_by()
        .values("expense")
        .annotate(total=Sum("amount"))
        .values("total")
    )
    return (
        Expense.objects.filter(facility=facility)
        .select_related("category", "supplier", "created_by")
        .annotate(
            paid=Coalesce(
                Subquery(paid, output_field=money), Value(ZERO), output_field=money
            )
        )
    )


def unpaid(facility):
    return expenses(facility).filter(
        status__in=(Expense.WAITING, Expense.APPROVED), paid__lt=F("amount")
    )


def bill_key(number):
    return "".join(c for c in number if c.isalnum()).upper()


def same_bill(facility, supplier, number, but=None):
    """An earlier bill of this supplier with this number, if there is one."""
    key = bill_key(number)
    if not supplier or not key:
        return None
    return (
        Expense.objects.filter(facility=facility, supplier=supplier, bill_key=key)
        .exclude(status__in=(Expense.CANCELLED, Expense.REFUSED))
        .exclude(pk=but and but.pk)
        .order_by("pk")
        .first()
    )


# --- The month ----------------------------------------------------------------------


def summary(facility, first, last):
    income = received(facility, first, last)
    income_on = dict(
        income.annotate(day=TruncDate("when"))
        .order_by()
        .values_list("day")
        .annotate(total=Sum("signed"))
    )
    sources = dict(
        income.order_by().values_list("issuer_type").annotate(total=Sum("signed"))
    )
    paid = ExpensePayment.objects.filter(facility=facility)
    out_on = moved(paid, first, last, "day")
    categories = moved(paid, first, last, "expense__category__name")
    into, out = sum(income_on.values(), ZERO), sum(out_on.values(), ZERO)
    owed = unpaid(facility).aggregate(
        total=Sum(F("amount") - F("paid")),
        late=Sum(F("amount") - F("paid"), filter=Q(due_date__lt=localdate())),
    )
    return {
        "income": into,
        "refunded": income.filter(is_credit_note=True).aggregate(t=Sum("amount"))["t"]
        or ZERO,
        "sources": largest_first(sources),
        "expenses": out,
        "categories": largest_first({name: n for (name,), n in categories.items()}),
        "left": into - out,
        "days": [
            {
                "date": day,
                "income": income_on.get(day, ZERO),
                "expenses": out_on[(day,)],
            }
            for day in days_between(first, last)
        ],
        "cash_difference": counts(facility)
        .filter(last__range=(first, last))
        .aggregate(t=Sum(F("counted") - F("expected")))["t"]
        or ZERO,
        "unpaid": owed["total"] or ZERO,
        "overdue": owed["late"] or ZERO,
    }


def largest_first(found):
    return [
        {"name": name, "amount": amount}
        for name, amount in sorted(found.items(), key=lambda pair: -pair[1])
        if amount
    ]
