"""The day book as a CSV file for the hospital's accountant.

Plain CSV on purpose. TallyPrime documents importing Excel, XML and JSON, and needs the
hospital's own ledger names in them, so this file does not claim to go straight into
Tally: https://help.tallysolutions.com/import-data-in-tally/
"""

import csv
import io
from decimal import Decimal

from django.db.models import Q
from django.utils.timezone import localdate

from care_books.books import STANDS, ZERO, counts, received
from care_books.models import BankMove, Expense, ExpensePayment

# Accountants build sheets on these. Add new ones at the end; never rename or move.
COLUMNS = (
    "date",
    "type",
    "name",
    "category",
    "in",
    "out",
    "method",
    "bill_number",
    "tax",
    "bill_amount",
    "entry",
)
METHODS = {
    "cash": "Cash",
    "bank": "Bank",
    "card": "Card",
    "upi": "UPI",
    # CARE's own codes, named as on the Reports page.
    "ccca": "Credit card",
    "cchk": "Credit check",
    "cdac": "Credit or debit account",
    "chck": "Cheque",
    "ddpo": "Direct deposit",
    "debc": "Debit card",
}


# Also the wide forms of the same signs, which some programs read alike.
FORMULA = ("=", "+", "-", "@", "\uff1d", "\uff0b", "\uff0d", "\uff20")


def safe(value):
    """A spreadsheet runs a cell that starts like this as a formula."""
    text = str(value or "")
    if text[:1] in ("\t", "\r", "\n") or text.lstrip()[:1] in FORMULA:
        return f"'{text}"
    return text


def number(value):
    """Two decimals, or more where CARE has more, so the column adds up exactly."""
    if value is None:
        return ""
    short = value.quantize(Decimal("0.01"))
    return str(short) if short == value else format(value.normalize(), "f")


def into_or_out(amount):
    return {"in": amount} if amount > 0 else {"out": -amount}


def day_book(facility, first, last):
    """Rows of every movement and every bill in these dates, oldest first."""
    rows = [
        *income_rows(facility, first, last),
        *expense_rows(facility, first, last),
        *bank_rows(facility, first, last),
    ]
    for count in counts(facility).filter(last__range=(first, last)):
        if count.difference:
            rows.append(
                {
                    "date": count.last,
                    "type": "Cash extra" if count.difference > 0 else "Cash short",
                    "method": "Cash",
                    **into_or_out(count.difference),
                }
            )
    return sorted(rows, key=lambda row: row["date"])


def income_rows(facility, first, last):
    # No patient names: the bill number, or CARE's id of the payment, finds it again.
    for when, signed, method, issuer, kind, bill, entry in (
        received(facility, first, last)
        .order_by("when", "pk")
        .values_list(
            "when",
            "signed",
            "method",
            "issuer_type",
            "reconciliation_type",
            "target_invoice__number",
            "external_id",
        )
    ):
        yield {
            "date": localdate(when),
            "type": "Income" if signed >= 0 else "Refund",
            "name": "Insurance company" if issuer == "insurer" else "Patient",
            "category": "Advance" if kind == "advance" else "Payment",
            "method": METHODS.get(method, method),
            "bill_number": bill,
            "entry": entry,
            **into_or_out(signed),
        }


def expense_rows(facility, first, last):
    def describe(expense):
        return {
            "name": expense.supplier.name if expense.supplier else "",
            "category": expense.category.name,
            "bill_number": expense.bill_number,
            "entry": f"E-{expense.number}",
        }

    # The bill has its own row with the tax, so part payments never repeat the tax.
    for expense in (
        Expense.objects.filter(
            facility=facility,
            date__range=(first, last),
            status__in=(Expense.WAITING, Expense.APPROVED),
        )
        .select_related("supplier", "category")
        .order_by("number")
    ):
        yield {
            "date": expense.date,
            "type": "Bill"
            if expense.status == Expense.APPROVED
            else "Bill waiting for approval",
            "tax": expense.tax_amount,
            "bill_amount": expense.amount,
            **describe(expense),
        }
    for payment in (
        ExpensePayment.objects.filter(within(first, last), facility=facility)
        .select_related("expense__supplier", "expense__category")
        .order_by("pk")
    ):
        row = {
            "method": METHODS.get(payment.method, payment.method),
            **describe(payment.expense),
        }
        if stands(payment) and first <= payment.date <= last:
            yield {
                "date": payment.date,
                "type": "Expense paid",
                "out": payment.amount,
                **row,
            }
        if payment.reversed_on and first <= payment.reversed_on <= last:
            yield {
                "date": payment.reversed_on,
                "type": "Cancelled payment",
                "in": payment.amount,
                **row,
            }


def within(first, last):
    return (STANDS & Q(date__range=(first, last))) | Q(reversed_on__range=(first, last))


def stands(entry):
    return entry.cancelled_at is None or entry.reversed_on is not None


def bank_rows(facility, first, last):
    """Two rows each, cash and bank, so they never change the total."""
    for move in BankMove.objects.filter(
        within(first, last), facility=facility
    ).order_by("pk"):
        to_bank = move.kind == BankMove.TO_BANK
        name = "Cash to bank" if to_bank else "Cash from bank"
        cash = -move.amount if to_bank else move.amount
        for day, sign, kind in (
            (move.date if stands(move) else None, 1, name),
            (move.reversed_on, -1, f"Cancelled: {name.lower()}"),
        ):
            if day and first <= day <= last:
                for method, amount in (("Cash", cash), ("Bank", -cash)):
                    yield {
                        "date": day,
                        "type": kind,
                        "method": method,
                        **into_or_out(sign * amount),
                    }


def to_csv(rows):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(COLUMNS)
    numbers = {"in", "out", "tax", "bill_amount"}
    for row in rows:
        writer.writerow(
            number(row.get(name)) if name in numbers else safe(row.get(name))
            for name in COLUMNS
        )
    return out.getvalue()


def totals(rows):
    """To check the file against the month on screen."""
    into = sum((r.get("in", ZERO) for r in rows if r["type"] == "Income"), ZERO)
    back = sum((r.get("out", ZERO) for r in rows if r["type"] == "Refund"), ZERO)
    paid = sum((r["out"] for r in rows if r["type"] == "Expense paid"), ZERO)
    undone = sum((r["in"] for r in rows if r["type"] == "Cancelled payment"), ZERO)
    return {"income": into - back, "expenses": paid - undone}
