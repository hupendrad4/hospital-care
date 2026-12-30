"""Real, separate connections, as when two people press the button together."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from care.utils.tests.base import CareAPITestBase
from django.db import connections
from rest_framework.test import APIClient, APITransactionTestCase

from care_books.models import Books, CashCount, Expense, ExpensePayment
from care_books.tests.base import BooksFixtures, day


class RaceTests(BooksFixtures, APITransactionTestCase):
    for _name in dir(CareAPITestBase):
        if _name.startswith(("create_", "attach_")) or _name == "fake":
            locals()[_name] = getattr(CareAPITestBase, _name)

    def setUp(self):
        super().setUp()
        self.build()

    def race(self, *calls):
        """Each call is (user, path, body). Returns the status codes in order."""
        barrier = Barrier(len(calls))

        def run(call):
            user, path, body = call
            client = APIClient()
            client.force_authenticate(user=user)
            try:
                barrier.wait()
                return client.post(self.url(path), body, format="json").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(len(calls)) as pool:
            return list(pool.map(run, calls))

    def test_two_people_paying_one_bill(self):
        for _ in range(3):
            bill = self.spend(100)
            path = f"expenses/{bill['id']}/pay/"
            codes = self.race(
                *[
                    (user, path, {"amount": 60, "method": method})
                    for user in (self.clerk, self.boss)
                    for method in ("cash", "bank")
                ]
            )
            self.assertEqual(sorted(codes), [200, 409, 409, 409])
            self.assertEqual(
                ExpensePayment.objects.filter(expense__external_id=bill["id"]).count(),
                1,
            )

    def test_two_people_closing_one_day(self):
        self.set_up()
        body = {"last": str(day()), "expected": 1000, "total": 1000}
        codes = self.race(
            *[(u, "cash/count/", body) for u in (self.clerk, self.boss, self.second)]
        )
        self.assertEqual(sorted(codes), [200, 409, 409])
        count = CashCount.objects.get()
        others = [
            u for u in (self.clerk, self.boss, self.second) if u != count.created_by
        ]
        path = f"cash/{count.external_id}/confirm/"
        self.assertEqual(
            sorted(self.race(*[(u, path, {}) for u in others])), [200, 409]
        )

    def test_a_cash_expense_while_the_day_is_closed(self):
        self.set_up(start=day())
        self.race(
            (self.boss, "expenses/", self.body(100, method="cash")),
            (
                self.clerk,
                "cash/count/",
                {"last": str(day()), "expected": 1000, "total": 1000},
            ),
        )
        payment = ExpensePayment.objects.get()
        count = CashCount.objects.first()
        if count:
            # Either it was counted, or it went to the next day. Never in between.
            self.assertEqual(count.spent, 0)
            self.assertEqual(payment.date, day(-1))
        else:
            self.assertEqual(payment.date, day())

    def test_the_first_entries_of_a_hospital_and_the_same_bill_twice(self):
        body = self.body(
            10, supplier=str(self.shop.external_id), bill_number="B1", method="cash"
        )
        codes = self.race(
            *[(u, "expenses/", body) for u in (self.clerk, self.boss, self.second)]
        )
        self.assertEqual(sorted(codes), [200, 400, 400])
        self.assertEqual(Books.objects.count(), 1)
        self.assertEqual(Expense.objects.count(), 1)

    def test_two_people_deciding_one_expense(self):
        self.set_up(limit=50)
        big = self.spend(100)
        path = f"expenses/{big['id']}/decide/"
        codes = self.race(
            (self.boss, path, {"approve": True, "version": 1}),
            (self.second, path, {"approve": False, "version": 1, "reason": "No"}),
        )
        self.assertEqual(sorted(codes), [200, 409])
