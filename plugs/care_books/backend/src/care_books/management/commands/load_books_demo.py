"""Sample expenses and a cash book for the last days. Safe to repeat.

Only this add-on's own tables. The income shown is whatever CARE already has.
"""

from datetime import timedelta
from decimal import Decimal

from care.emr.models.organization import FacilityOrganizationUser
from care.facility.models import Facility
from care.utils.time_util import care_now
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.timezone import localdate

from care_books.books import bill_key, cash_book, last_count, lock_books
from care_books.models import (
    BankMove,
    CashCount,
    Category,
    Expense,
    ExpenseEvent,
    ExpensePayment,
    Supplier,
)
from care_books.views import COMMON

MARK = "Sample"
SUPPLIERS = (
    ("Sample Medical Supplies", "+91 90000 00001"),
    ("Sample Power Company", "+91 90000 00002"),
    ("Sample Lift Repairs", "+91 90000 00003"),
)
# Days ago, category, supplier, amount, tax on the bill, bill number, paid, how, due in.
EXPENSES = (
    (12, "Rent", None, 85000, None, "", 85000, "bank", None),
    (10, "Salaries", None, 240000, None, "", 240000, "bank", None),
    (9, "Medicines and supplies", 0, 41300, 6300, "SMS-1041", 20000, "upi", 15),
    (7, "Electricity and water", 1, 32450, None, "PC-887", 0, None, 5),
    (5, "Repairs and maintenance", 2, 5900, 900, "LR-22", 5900, "card", None),
    (3, "Food", None, 1850, None, "", 1850, "cash", None),
    (2, "Cleaning and laundry", None, 1200, None, "", 1200, "cash", None),
    (1, "Medicines and supplies", 0, 68000, 10370, "SMS-1066", 0, None, 20),
    (0, "Food", None, 940, None, "", 940, "cash", None),
)
LIMIT = Decimal(50000)
OPENING = Decimal(20000)


class Command(BaseCommand):
    help = "Add sample suppliers, expenses, a cash deposit and two closed cash days."

    def add_arguments(self, parser):
        parser.add_argument("--facility", required=True, help="The hospital's id")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("This is sample data, so it needs DEBUG=True")
        facility = Facility.objects.filter(external_id=options["facility"]).first()
        if not facility:
            raise CommandError("No hospital has this id")
        self.facility, self.today = facility, localdate()
        books = lock_books(facility)
        if Expense.objects.filter(facility=facility, note__startswith=MARK).exists():
            self.stdout.write("0 expenses added, the sample is already there")
            return
        categories = {
            name: Category.objects.get_or_create(
                facility=facility, name__iexact=name, defaults={"name": name}
            )[0]
            for name in COMMON
        }
        suppliers = [
            Supplier.objects.get_or_create(
                facility=facility,
                name__iexact=name,
                defaults={"name": name, "phone": phone},
            )[0]
            for name, phone in SUPPLIERS
        ]
        new_cash_book = not last_count(facility) and not books.cash_start
        if new_cash_book:
            books.cash_start, books.opening_cash = self.day(4), OPENING
        if books.approval_limit is None:
            books.approval_limit = LIMIT
        for row in EXPENSES:
            self.add_expense(books, categories, suppliers, *row)
        books.save()
        if new_cash_book:
            BankMove.objects.create(
                facility=facility,
                kind=BankMove.TO_BANK,
                amount=5000,
                date=self.day(2),
                entered_date=self.day(2),
                reference="Sample deposit slip",
            )
            self.close_days(books)
        self.stdout.write(
            f"{len(EXPENSES)} expenses added, "
            f"{'cash book started' if new_cash_book else 'cash book left as it was'}"
        )

    def day(self, ago):
        return self.today - timedelta(days=ago)

    def add_expense(
        self,
        books,
        categories,
        suppliers,
        ago,
        category,
        who,
        amount,
        tax,
        bill,
        paid,
        how,
        due,
    ):
        facility, day = self.facility, self.day(ago)
        # Old rent and salaries count as already approved; the newest bill waits.
        above = amount > books.approval_limit and not paid
        books.last_number += 1
        expense = Expense.objects.create(
            facility=facility,
            number=books.last_number,
            date=day,
            category=categories[category],
            supplier=None if who is None else suppliers[who],
            amount=amount,
            tax_amount=tax,
            bill_number=bill,
            bill_key=bill_key(bill),
            due_date=due and day + timedelta(days=due),
            note=f"{MARK}, not a real expense",
            status=Expense.WAITING if above else Expense.APPROVED,
        )
        ExpenseEvent.objects.create(expense=expense, action="entered")
        if paid:
            closed = how == "cash" and last_count(facility)
            date = max(day, closed.last + timedelta(days=1)) if closed else day
            ExpensePayment.objects.create(
                facility=facility,
                expense=expense,
                amount=paid,
                method=how,
                date=date,
                entered_date=day,
            )

    def close_days(self, books):
        """Two closed days, the second one a little short."""
        people = list(
            FacilityOrganizationUser.objects.filter(
                organization__facility=self.facility, user__is_active=True
            )
            .order_by("user")
            .distinct("user")
            .values_list("user", flat=True)[:2]
        )
        if len(people) < 2:  # noqa: PLR2004
            return
        for ago, short in ((2, 0), (1, 10)):
            figures = cash_book(books, self.day(ago))
            figures.pop("refunds")
            CashCount.objects.create(
                facility=self.facility,
                **figures,
                counted=max(figures["expected"] - short, 0),
                explanation="Sample: small change given wrongly" if short else "",
                status=CashCount.CONFIRMED,
                created_by_id=people[0],
                confirmed_by_id=people[1],
                confirmed_at=care_now(),
            )
