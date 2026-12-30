"""Double-entry accounts, worked out from what the hospital already recorded.

Nothing is typed twice. Bills, payments, expenses, bank deposits, cash counts and final
payslips each make their own entry here. Only entries of the accountant are stored
(`LedgerEntry`): opening balances, loans, wear of equipment.

A bill counts on the day it is made, not when it is paid. So the profit here differs
from "money left" on the Month page, which counts money.

Amounts have one sign: debit above zero, credit below. Every entry adds up to zero.
"""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from care_reports.money import bills
from django.apps import apps
from django.db.models import Q, Sum
from django.db.models.functions import TruncDate
from django.utils.timezone import localdate

from care_books import gst
from care_books.books import (
    CARE_CASH,
    DAY,
    STANDS,
    ZERO,
    books_of,
    counts,
    paise,
    received,
)
from care_books.export import METHODS
from care_books.models import (
    BankMove,
    Category,
    ClosedMonth,
    Expense,
    ExpensePayment,
    LedgerAccount,
    LedgerEntry,
    OnlinePayment,
)

ASSET, LIABILITY, CAPITAL, INCOME, EXPENSE = LedgerAccount.GROUPS
BUILT_IN = {
    "cash": ("Cash", ASSET),
    "bank": ("Bank", ASSET),
    "gateway": ("Online payments on their way to the bank", ASSET),
    "patients": ("Patients and insurers: unpaid bills less advances", ASSET),
    "gst_in": ("GST paid on purchases", ASSET),
    "equipment": ("Equipment and furniture", ASSET),
    "suppliers": ("Suppliers: bills to pay", LIABILITY),
    "salaries_due": ("Salaries to pay", LIABILITY),
    "pf_due": ("Provident fund to pay", LIABILITY),
    "esi_due": ("ESI to pay", LIABILITY),
    "pt_due": ("Professional tax to pay", LIABILITY),
    "tds_due": ("Income tax of staff to pay", LIABILITY),
    "staff_due": ("Other amounts kept from salaries", LIABILITY),
    "gst_out": ("GST to pay on bills", LIABILITY),
    "capital": ("Owner's money and opening balance", CAPITAL),
    "salaries": ("Salaries", EXPENSE),
    "employer_cost": ("PF and ESI paid by the hospital", EXPENSE),
    "gst_lost": ("GST that cannot be claimed", EXPENSE),
    "gateway_fee": ("Online payment charges", EXPENSE),
    "cash_difference": ("Cash short or extra", EXPENSE),
    "rounding": ("Rounding of bills", INCOME),
}
FROM_PAY = ("salaries_due", "pf_due", "esi_due", "pt_due", "tds_due", "staff_due")


def year_start(day):
    return date(day.year if day.month >= 4 else day.year - 1, 4, 1)  # noqa: PLR2004


def month_end(day):
    return (day.replace(day=28) + timedelta(days=4)).replace(day=1) - DAY


def starts(books):
    """The accounts begin with the cash book, or with this tax year."""
    return books.cash_start or year_start(localdate())


def entry(day, kind, note, lines, ref=""):
    """Drops zeros. Anything that does not add up would be a fault in this file."""
    kept = defaultdict(lambda: ZERO)
    for account, amount in lines:
        kept[account] += Decimal(amount or 0)
    kept = {account: amount for account, amount in kept.items() if amount}
    if sum(kept.values(), ZERO):
        message = f"Entry does not balance: {kind} {day} {ref}"
        raise ValueError(message)
    return {"date": day, "kind": kind, "note": note, "ref": ref, "lines": kept}


# --- Each source ----------------------------------------------------------------------


def opening(facility, books, start):
    """What was open on the first day, from the records before it."""
    before = start - DAY
    day_one = date(2000, 1, 1)
    owed = (
        bills(facility)
        .filter(when__date__lt=start)
        .aggregate(t=Sum("total_gross"))["t"]
        or ZERO
    )
    paid = received(facility, day_one, before).aggregate(t=Sum("signed"))["t"] or ZERO
    due = (
        Expense.objects.filter(
            facility=facility, status=Expense.APPROVED, date__lt=start
        ).aggregate(t=Sum("amount"))["t"]
        or ZERO
    )
    settled = (
        ExpensePayment.objects.filter(
            STANDS, facility=facility, date__lt=start
        ).aggregate(t=Sum("amount"))["t"]
        or ZERO
    )
    patients, suppliers = owed - paid, settled - due
    cash = books.opening_cash if books.cash_start else ZERO
    yield entry(
        start,
        "opening",
        "Opening balance",
        [
            ("cash", cash),
            ("patients", patients),
            ("suppliers", suppliers),
            ("capital", -(cash + patients + suppliers)),
        ],
    )


def billed(facility, first, last):
    days = defaultdict(lambda: defaultdict(lambda: ZERO))
    for row in gst.sold(facility, first, last):
        tax = row["cgst"] + row["sgst"] + row["igst"]
        days[row["day"]]["gst_out"] -= tax
        days[row["day"]][f"income:{row['category']}"] -= row["total"] - tax
    totals = (
        bills(facility)
        .annotate(day=TruncDate("when"))
        .filter(day__range=(first, last))
        .order_by()
        .values_list("day")
        .annotate(total=Sum("total_gross"))
    )
    for day, total in totals:
        lines = days[day]
        rest = total + sum(lines.values(), ZERO)
        yield entry(
            day,
            "bills",
            "Bills of the day",
            [("patients", total), *lines.items(), ("rounding", -rest)],
        )


def collected(facility, first, last):
    online = online_payments(facility)
    rows = (
        received(facility, first, last)
        .annotate(day=TruncDate("when"))
        .order_by()
        .values_list("day", "method", "pk", "signed")
    )
    found = defaultdict(lambda: ZERO)
    for day, method, pk, signed in rows:
        place = "gateway" if pk in online else "bank"
        if method == CARE_CASH:
            place = "cash"
        found[day, place, method] += signed
    for (day, place, method), total in found.items():
        yield entry(
            day,
            "received",
            f"Received: {METHODS.get(method, method)}",
            [(place, total), ("patients", -total)],
        )


def online_payments(facility):
    """Payments that came through the payment company (gateway.py)."""
    return set(
        OnlinePayment.objects.filter(
            facility=facility, payment__isnull=False
        ).values_list("payment", flat=True)
    )


def first_pay_month(facility):
    """From the end of this month on, a salary paid is one a payslip made due."""
    if not apps.is_installed("care_payroll"):
        return None
    from care_payroll.models import PayRun

    month = (
        PayRun.objects.filter(facility=facility, reopened_at__isnull=True)
        .order_by("month")
        .values_list("month", flat=True)
        .first()
    )
    return month and month_end(month)


def cost_account(category, day, paid_from):
    place = category.posts_to
    if place in FROM_PAY and (paid_from is None or day < paid_from):
        return f"cost:{category.external_id}"
    return place or f"cost:{category.external_id}"


def spent(facility, first, last, *, registered):
    paid_from = first_pay_month(facility)
    claimed = set(gst.bought(facility, first, last).values_list("pk", flat=True))
    for row in (
        Expense.objects.filter(
            facility=facility, status=Expense.APPROVED, date__range=(first, last)
        )
        .select_related("category", "supplier")
        .order_by("number")
    ):
        tax = row.tax_amount if registered and row.pk in claimed else ZERO
        yield entry(
            row.date,
            "expense",
            " · ".join(
                x for x in (row.category.name, row.supplier and row.supplier.name) if x
            ),
            [
                (cost_account(row.category, row.date, paid_from), row.amount - tax),
                ("gst_in", tax),
                ("suppliers", -row.amount),
            ],
            f"E-{row.number}",
        )
    for row in (
        ExpensePayment.objects.filter(facility=facility)
        .filter(
            Q(date__range=(first, last)) & STANDS | Q(reversed_on__range=(first, last))
        )
        .select_related("expense__category")
        .order_by("pk")
    ):
        place = "cash" if row.is_cash else "bank"
        for day, sign, text in moves(row, first, last, "Paid"):
            yield entry(
                day,
                "paid",
                f"{text}: {row.expense.category.name}",
                [("suppliers", sign * row.amount), (place, -sign * row.amount)],
                f"E-{row.expense.number}",
            )


def moves(row, first, last, text):
    """The day it moved, and the day it came back if it was cancelled later."""
    if first <= row.date <= last and (row.cancelled_at is None or row.reversed_on):
        yield row.date, 1, text
    if row.reversed_on and first <= row.reversed_on <= last:
        yield row.reversed_on, -1, f"Cancelled, {text.lower()}"


def banked(facility, first, last):
    for row in BankMove.objects.filter(facility=facility).filter(
        Q(date__range=(first, last)) & STANDS | Q(reversed_on__range=(first, last))
    ):
        to_bank = row.kind == BankMove.TO_BANK
        name = "Cash to bank" if to_bank else "Cash from bank"
        amount = row.amount if to_bank else -row.amount
        for day, sign, text in moves(row, first, last, name):
            yield entry(
                day,
                "bank",
                text,
                [("bank", sign * amount), ("cash", -sign * amount)],
                row.reference,
            )


def counted(facility, first, last):
    for count in counts(facility).filter(last__range=(first, last)):
        gap = count.counted - count.expected
        if gap:
            yield entry(
                count.last,
                "count",
                "Cash counted",
                [("cash", gap), ("cash_difference", -gap)],
            )


def salaries(facility, first, last):
    """Totals of a final month only: who sees the accounts may not see one's pay."""
    if not apps.is_installed("care_payroll"):
        return
    from care_payroll.legal import returns
    from care_payroll.models import PayRun
    from care_payroll.payroll import settings_for

    for run in PayRun.objects.filter(facility=facility, reopened_at__isnull=True):
        day = month_end(run.month)
        if not first <= day <= last:
            continue
        gross = net = ZERO
        for data in run.slips.values_list("data", flat=True):
            gross += Decimal(data["earned"]) + Decimal(data["added"])
            net += Decimal(data["net"])
        totals = {
            kind: {key: Decimal(value) for key, value in row.items()}
            for kind, row in returns(run, settings_for(facility))["totals"].items()
        }
        pf, esi = totals["pf"], totals["esi"]
        tds, pt = totals["tds"]["total"], totals["pt"]["total"]
        own = pf["employee"] + esi["employee"] + tds + pt
        employer = pf["total"] + esi["total"] - pf["employee"] - esi["employee"]
        yield entry(
            day,
            "pay",
            f"Salaries of {run.month:%B %Y}",
            [
                ("salaries", gross),
                ("employer_cost", employer),
                ("salaries_due", -net),
                ("pf_due", -pf["total"]),
                ("esi_due", -esi["total"]),
                ("tds_due", -tds),
                ("pt_due", -pt),
                ("staff_due", -(gross - net - own)),
            ],
        )


def tax_given_back(facility, begins, first, last):
    """Each month, the shared GST credit for the untaxed part of what was billed."""
    month = first.replace(day=1)
    while month <= last:
        end = min(month_end(month), last)
        # The whole month, also when only its last days are asked for.
        start = max(month, begins)
        rows = gst.sold(facility, start, end)
        value = {True: ZERO, False: ZERO}
        for row in rows:
            tax = row["cgst"] + row["sgst"] + row["igst"]
            value[bool(row["rate"])] += row["total"] - tax
        found = gst.credit(facility, start, end, value[False], sum(value.values()))
        if found["given_back"]:
            yield entry(
                end,
                "gst",
                "GST credit given back for untaxed treatment",
                [("gst_lost", found["given_back"]), ("gst_in", -found["given_back"])],
            )
        month = month_end(month) + DAY


def typed(facility, first, last):
    for row in LedgerEntry.objects.filter(
        facility=facility, date__range=(first, last), cancelled_at__isnull=True
    ).order_by("date", "pk"):
        yield entry(
            row.date,
            "typed",
            row.note,
            [(line["account"], Decimal(line["amount"])) for line in row.lines],
            str(row.external_id),
        )


def entries(facility, last, first=None):
    """Every entry from `first` (or the start of the accounts) to `last`, by date."""
    books = books_of(facility)
    start = starts(books)
    if last < start:
        return []
    begin = max(first or start, start)
    registered = bool(books.gstin)
    found = [
        *(opening(facility, books, start) if begin == start else ()),
        *billed(facility, begin, last),
        *collected(facility, begin, last),
        *spent(facility, begin, last, registered=registered),
        *banked(facility, begin, last),
        *counted(facility, begin, last),
        *salaries(facility, begin, last),
        *(tax_given_back(facility, start, begin, last) if registered else ()),
        *typed(facility, begin, last),
    ]
    order = {"opening": 0, "bills": 1}
    found = [row for row in found if row["lines"]]
    return sorted(found, key=lambda row: (row["date"], order.get(row["kind"], 2)))


# --- What people read --------------------------------------------------------------------


def accounts(facility):
    """{key: (name, group)} of every account there can be."""
    found = dict(BUILT_IN)
    # Also those no longer used: old entries keep them.
    for row in Category._base_manager.filter(facility=facility):  # noqa: SLF001
        found[f"cost:{row.external_id}"] = (row.name, EXPENSE)
    for row in LedgerAccount._base_manager.filter(facility=facility):  # noqa: SLF001
        found[f"own:{row.external_id}"] = (row.name, row.group)
    return found


def name_group(known, key):
    if key.startswith("income:"):
        title = key.removeprefix("income:")
        return title or "Other bills", INCOME
    return known.get(key, (key, ASSET))


def balances(rows):
    found = defaultdict(lambda: ZERO)
    for row in rows:
        for account, amount in row["lines"].items():
            found[account] += amount
    return found


def statement(facility, first, last):
    """Each account: what it was before `first`, debit and credit since, and the end."""
    known = accounts(facility)
    found = defaultdict(lambda: {"opening": ZERO, "debit": ZERO, "credit": ZERO})
    for row in entries(facility, last):
        for account, amount in row["lines"].items():
            if row["date"] < first:
                found[account]["opening"] += amount
            else:
                found[account]["debit" if amount > 0 else "credit"] += abs(amount)
    result = []
    for key, amounts in found.items():
        name, group = name_group(known, key)
        result.append(
            {
                "key": key,
                "name": name,
                "group": group,
                "built_in": key in BUILT_IN,
                **amounts,
                "closing": amounts["opening"] + amounts["debit"] - amounts["credit"],
            }
        )
    order = list(LedgerAccount.GROUPS)
    keys = list(BUILT_IN)
    return sorted(
        result,
        key=lambda row: (
            order.index(row["group"]),
            keys.index(row["key"]) if row["key"] in BUILT_IN else len(keys),
            row["name"],
        ),
    )


def closed(facility):
    return ClosedMonth.objects.filter(facility=facility, reopened_at__isnull=True)


def is_closed(facility, day):
    return closed(facility).filter(month=day.replace(day=1)).exists()


def freeze(facility, month):
    """What `ClosedMonth` keeps."""
    end = month_end(month)
    return {
        "balances": {
            key: str(paise(amount))
            for key, amount in balances(entries(facility, end)).items()
        },
        "gst": gst.short(facility, month, end),
    }


def changed_since(facility, row):
    """Accounts whose balance at the end of a closed month is not what it was."""
    now = freeze(facility, row.month)
    known = accounts(facility)
    found = [
        {
            "name": name_group(known, key)[0],
            "built_in": key in BUILT_IN,
            "then": Decimal(row.balances.get(key, 0)),
            "now": Decimal(now["balances"].get(key, 0)),
        }
        for key in sorted({*row.balances, *now["balances"]})
        if row.balances.get(key, "0.00") != now["balances"].get(key, "0.00")
    ]
    return {"accounts": found, "gst": now["gst"] if now["gst"] != row.gst else None}


def journal_file(facility, first, last):
    known = accounts(facility)
    rows = []
    for i, row in enumerate(entries(facility, last, first), 1):
        for key, amount in row["lines"].items():
            name, group = name_group(known, key)
            rows.append(
                (
                    row["date"],
                    i,
                    row["note"],
                    "" if row["kind"] == "typed" else row["ref"],
                    name,
                    group,
                    amount if amount > 0 else None,
                    -amount if amount < 0 else None,
                )
            )
    return gst.write(
        ("date", "entry", "note", "reference", "account", "group", "debit", "credit"),
        rows,
    )
