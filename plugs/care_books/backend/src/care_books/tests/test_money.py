import csv
import io
from decimal import Decimal

from care.utils.tests.base import CareAPITestBase
from care_reports.money import money

from care_books.books import collected
from care_books.export import COLUMNS, safe
from care_books.models import Expense
from care_books.tests.base import BooksFixtures, at, day


class MoneyTests(BooksFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()

    def mixed(self):
        """Every kind of payment, around the midnights of yesterday."""
        yesterday = day(1)
        self.receive(500, at(yesterday, 0, 0))
        self.receive(70, at(yesterday, 23, 59))
        self.receive(9000, at(yesterday, 24, 0))
        self.receive(9000, at(yesterday, -1))
        self.receive("33.335", at(yesterday), method="debc")
        self.receive(300, at(yesterday, 0), method="ddpo", issuer_type="insurer")
        self.receive(80, at(yesterday), reconciliation_type="advance")
        self.receive(100, at(yesterday), is_credit_note=True)
        self.receive(400, at(yesterday), reconciliation_type="adjustment")
        self.receive(400, at(yesterday), status="cancelled")
        self.receive(400, at(yesterday), status="entered_in_error")
        self.receive(400, at(yesterday), outcome="queued")
        late = self.receive(11, None)
        type(late).objects.filter(pk=late.pk).update(
            payment_datetime=None, created_date=at(yesterday, 23, 30)
        )
        other = self.create_facility(user=self.create_user())
        self.receive(7777, at(yesterday), facility=other)

    def summary(self, first=None, last=None, by=None, code=200):
        return self.send(
            by or self.boss,
            "get",
            "summary/",
            {"first": first or day(), "last": last or first or day()},
            code,
        )

    def test_income_is_the_same_as_on_the_reports_page(self):
        self.mixed()
        for first, last in ((1, 1), (2, 2), (0, 0), (5, 0), (1, 0), (9, 8)):
            dates = day(first), day(last)
            theirs = money(self.facility, *dates)
            self.assertEqual(
                collected(self.facility, *dates), theirs["totals"]["collected"]
            )
            ours = self.summary(*dates)
            self.assertAlmostEqual(ours["income"], float(theirs["totals"]["collected"]))
            self.assertEqual(
                [round(d["income"], 3) for d in ours["days"]],
                [round(float(d["collected"]), 3) for d in theirs["days"]],
            )
        self.assertEqual(collected(self.facility, day(1), day(1)), Decimal("894.335"))

    def test_money_left_counts_what_was_paid_and_shows_unpaid_bills_apart(self):
        self.receive(1000)
        self.spend(300, method="upi")
        bill = self.spend(500, category=str(self.food.external_id), due_date=str(day()))
        self.pay(bill, 200)
        gone = self.spend(50, method="cash")
        self.act(gone, "cancel", reason="Typed twice")
        found = self.summary()
        self.assertEqual(
            (found["income"], found["expenses"], found["left"], found["unpaid"]),
            (1000, 500, 500, 300),
        )
        self.assertEqual(
            found["categories"],
            [{"name": "Rent", "amount": 300}, {"name": "Food", "amount": 200}],
        )
        self.assertEqual(found["overdue"], 0)
        self.assertEqual(len(found["days"]), 1)

    def export(self, first=0, last=0, by=None, code=200):
        return self.send(
            by or self.boss,
            "get",
            "summary/export/",
            {"first": day(first), "last": day(last)},
            code,
        )

    def read(self, **kwargs):
        return list(csv.DictReader(io.StringIO(self.export(**kwargs)["csv"])))

    def test_the_accountants_file_adds_up_and_names_no_patient(self):
        self.mixed()
        self.set_up()
        self.receive(250, target_invoice=self.bill())
        bill = self.spend(
            1180, tax_amount=180, bill_number="A-1", supplier=str(self.shop.external_id)
        )
        self.pay(bill, 500, method="cash")
        self.pay(bill, 680)
        self.send(self.clerk, "post", "bank/", {"kind": "to_bank", "amount": 400})
        rows = self.read(first=2)
        self.assertEqual(tuple(rows[0]), COLUMNS)

        def total(column, *types):
            return sum(
                Decimal(r[column] or 0) for r in rows if not types or r["type"] in types
            )

        self.assertEqual(
            total("in", "Income") - total("out", "Refund"),
            collected(self.facility, day(2), day()),
        )
        self.assertEqual(total("tax"), 180)
        self.assertEqual(total("out", "Expense paid"), 1180)
        self.assertEqual(total("in", "Cash to bank"), total("out", "Cash to bank"))
        income = next(r for r in rows if r["bill_number"] == "INV-7")
        self.assertEqual((income["in"], income["method"]), ("250.00", "Cash"))
        self.assertNotIn("Private", self.export(first=2)["csv"])

    def test_cash_rows_lead_to_the_counted_cash(self):
        self.set_up()
        self.receive(500, at(day(1)))
        self.receive(40, at(day(1)), is_credit_note=True)
        wrong = self.spend(100, method="cash", paid_on=str(day(1)))
        self.close(day(1), total=1350, explanation="Ten short")
        self.act(wrong, "cancel", reason="Not ours")
        self.send(self.clerk, "post", "bank/", {"kind": "from_bank", "amount": 30})
        self.close()
        cash = [r for r in self.read(first=10) if r["method"] == "Cash"]
        self.assertEqual(
            1000 + sum(Decimal(r["in"] or 0) - Decimal(r["out"] or 0) for r in cash),
            1480,
        )
        found = self.export(first=10)
        self.assertEqual((found["income"], found["expenses"]), (460, 0))

    def test_a_name_that_looks_like_a_formula_is_only_text(self):
        for text in ("=1+1", "+1", "-1", "@SUM(A1)", " =1", "\t=1", "\uff1d1"):
            self.assertEqual(safe(text), f"'{text}")
        self.assertEqual(safe("A-1 = B"), "A-1 = B")
        self.shop.name = '=HYPERLINK("x")'
        self.shop.save()
        self.spend(5, supplier=str(self.shop.external_id), bill_number="@A1")
        row = self.read()[0]
        self.assertEqual(
            (row["name"], row["bill_number"]), ('\'=HYPERLINK("x")', "'@A1")
        )

    def test_only_those_who_may_see_the_books(self):
        nobody = self.member([])
        typist = self.member(["can_enter_books_expense"])
        for user in (nobody, typist):
            self.summary(by=user, code=403)
            self.export(by=user, code=403)
        self.send(nobody, "get", "config/", code=403)
        self.send(nobody, "get", "cash/", code=403)
        self.send(nobody, "get", "expenses/", code=403)
        self.assertEqual(
            self.send(typist, "get", "config/")["permissions"],
            {
                "view": False,
                "enter": True,
                "approve": False,
                "close": False,
                "manage": False,
            },
        )

    def test_another_hospital_sees_and_changes_nothing(self):
        expense = self.spend(100)
        self.set_up()
        count = self.count()
        other = self.create_facility(user=self.create_user())
        other.refresh_from_db()
        stranger = self.member(
            [
                "can_view_books",
                "can_enter_books_expense",
                "can_approve_books_expense",
                "can_close_books_cash_day",
                "can_manage_books",
            ],
            other,
        )
        for path in ("config/", "summary/", "summary/export/", "expenses/", "cash/"):
            self.send(stranger, "get", path, code=403)
        self.spend(by=stranger, code=403)
        self.set_up_as(stranger)
        # Through their own hospital's address, our ids do not exist.
        ours, self.facility = self.facility, other
        self.send(stranger, "get", f"expenses/{expense['id']}/", code=404)
        self.pay_as(stranger, expense)
        self.spend(by=stranger, code=404)
        self.confirm(count, by=stranger, code=404)
        self.send(
            stranger,
            "put",
            f"suppliers/{self.shop.external_id}/",
            {"name": "Mine"},
            404,
        )
        self.facility = ours
        self.assertEqual(Expense.objects.count(), 1)

    def set_up_as(self, user):
        self.send(
            user,
            "post",
            "config/settings/",
            {"approval_limit": 1, "cash_start": None},
            403,
        )

    def pay_as(self, user, expense):
        self.act(expense, "pay", by=user, code=404, amount=1, method="cash")
        self.act(expense, "cancel", by=user, code=404, reason="x")
