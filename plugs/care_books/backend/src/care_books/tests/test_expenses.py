from care.utils.tests.base import CareAPITestBase

from care_books.models import Category, Expense, ExpensePayment, Supplier
from care_books.tests.base import BooksFixtures, day


class ExpenseTests(BooksFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()

    def test_part_payments_never_pass_the_bill(self):
        bill = self.spend(1000, due_date=str(day(-5)))
        self.assertEqual((bill["paid"], bill["payments"]), (0, []))
        self.assertEqual(self.pay(bill, 400)["paid"], 400)
        self.pay(bill, "600.01", code=409)
        open_bills = self.send(self.clerk, "get", "expenses/unpaid/")["expenses"]
        self.assertEqual([b["number"] for b in open_bills], [bill["number"]])
        done = self.pay(bill, 600, method="upi", reference="T1")
        self.assertEqual([p["method"] for p in done["payments"]], ["bank", "upi"])
        self.pay(bill, 1, code=409)
        self.assertEqual(
            self.send(self.clerk, "get", "expenses/unpaid/")["expenses"], []
        )

    def test_above_the_limit_a_second_person_must_approve(self):
        self.set_up(limit=500)
        self.assertEqual(self.spend(500, method="cash")["status"], "approved")
        self.spend("500.01", method="cash", code=400)
        big = self.spend(501, by=self.boss)
        self.assertEqual(big["status"], "waiting")
        self.assertEqual((big["own"], big["payments"]), (True, []))
        self.pay(big, 501, code=409)
        self.act(big, "decide", self.boss, 403, approve=True, version=1)
        self.act(big, "decide", self.clerk, 403, approve=True, version=1)
        self.act(big, "decide", self.second, 409, approve=True, version=9)
        done = self.act(big, "decide", self.second, approve=True, version=1)
        self.assertEqual(done["status"], "approved")
        self.assertEqual([e["action"] for e in done["events"]], ["entered", "approved"])
        self.act(big, "decide", self.second, 409, approve=True, version=1)
        self.pay(big, 501)

    def test_whoever_changes_an_expense_may_not_approve_it(self):
        self.set_up(limit=500)
        big = self.spend(900)
        changed = self.change(big, 5000, by=self.second)
        self.assertEqual(changed["status"], "waiting")
        self.act(big, "decide", self.second, 403, approve=True, version=2)
        self.act(big, "decide", self.boss, 409, approve=True, version=1)
        self.act(big, "decide", self.boss, 400, approve=False, version=2)
        refused = self.act(
            big, "decide", self.boss, approve=False, version=2, reason="Too much"
        )
        self.assertEqual(refused["status"], "refused")
        self.pay(big, 5, code=409)

    def change(self, expense, amount, by=None, code=200, version=None, **extra):
        body = {"version": version or expense["version"], "reason": "Misread", **extra}
        return self.send(
            by or self.clerk,
            "put",
            f"expenses/{expense['id']}/",
            self.body(amount, **body),
            code,
        )

    def test_a_change_needs_a_reason_and_stays_in_the_history(self):
        self.set_up(limit=500)
        expense = self.spend(100, tax_amount=5)
        self.change(expense, 120, reason=" ", code=400)
        self.change(expense, 100, tax_amount="5.00", code=400)
        after = self.change(expense, 120, tax_amount=5)
        self.assertEqual(
            after["events"][-1]["changes"],
            [{"field": "amount", "from": "100.00", "to": "120.00"}],
        )
        self.assertEqual(after["events"][-1]["reason"], "Misread")
        self.change(expense, 130, code=409)
        # Raising an approved amount above the limit asks for approval again.
        self.pay(expense, 60)
        raised = self.change(after, 800)
        self.assertEqual(raised["status"], "waiting")
        self.pay(expense, 10, code=409)
        self.act(
            expense, "decide", self.boss, 409, approve=False, version=3, reason="No"
        )
        self.change(raised, 59, code=400)

    def test_a_cancelled_expense_keeps_its_history_and_its_payments(self):
        expense = self.spend(100, method="bank")
        self.act(expense, "cancel", code=400, reason="")
        done = self.act(expense, "cancel", reason="Typed twice")
        self.assertEqual((done["status"], done["paid"]), ("cancelled", 0))
        self.assertTrue(done["payments"][0]["cancelled"])
        self.assertEqual(done["events"][-1]["reason"], "Typed twice")
        self.act(expense, "cancel", code=409, reason="Again")
        self.pay(expense, 1, code=409)
        self.change(done, 5, code=409)
        self.assertEqual(ExpensePayment.objects.count(), 1)

    def test_a_cancelled_payment_leaves_the_bill_unpaid(self):
        paid = self.spend(100, method="upi")
        path = f"payments/{paid['payments'][0]['id']}/cancel/"
        self.send(self.clerk, "post", path, {"reason": "Bounced"})
        after = self.send(self.clerk, "post", path, {"reason": "Again"}, 409)
        after = self.send(self.clerk, "get", f"expenses/{paid['id']}/")
        self.assertEqual((after["paid"], after["status"]), (0, "approved"))

    def test_the_same_bill_twice_is_a_warning_not_a_wall(self):
        shop = str(self.shop.external_id)
        first = self.spend(100, supplier=shop, bill_number="INV-01")
        again = {"supplier": shop, "bill_number": " inv 01 "}
        self.spend(100, **again, code=400)
        found = self.send(self.clerk, "get", "expenses/duplicate/", again)["found"]
        self.assertEqual(found["number"], first["number"])
        self.assertIsNone(
            self.send(
                self.clerk, "get", "expenses/duplicate/", {**again, "but": first["id"]}
            )["found"]
        )
        self.spend(100, bill_number="INV-01")
        second = self.spend(100, **again, duplicate_ok=True)
        for expense in (first, second):
            self.act(expense, "cancel", reason="Wrong")
        self.spend(100, **again)

    def test_what_is_typed_is_checked(self):
        for wrong in (
            {"amount": "0"},
            {"amount": "-5"},
            {"amount": "1.234"},
            {"tax_amount": 101},
            {"date": str(day(-1))},
            {"due_date": str(day(1))},
            {"method": "cheque"},
        ):
            self.spend(**{"amount": 100, **wrong}, code=400)
        for gstin, code in (("22aaaaa0000a1z5", 200), ("22AAAAA", 400), ("", 200)):
            self.send(
                self.clerk,
                "post",
                "suppliers/",
                {"name": f"S{gstin}", "gstin": gstin, "phone": "+91 98765 43210"},
                code,
            )
        self.assertTrue(Supplier.objects.filter(gstin="22AAAAA0000A1Z5").exists())
        self.send(self.clerk, "post", "suppliers/", {"name": "test shop"}, 409)

    def test_a_stopped_category_stays_on_old_expenses(self):
        expense = self.spend(100)
        path = f"categories/{self.rent.external_id}/"
        self.send(self.clerk, "delete", path, code=403)
        self.send(self.boss, "delete", path)
        self.spend(100, code=404)
        self.assertEqual(self.change(expense, 90)["category"]["name"], "Rent")
        self.send(self.boss, "post", "categories/common/")
        # Only payments the law asks for are added to a list someone made.
        self.assertFalse(Category.objects.filter(name="Rent").exists())
        self.assertTrue(Category.objects.filter(posts_to="pf_due").exists())

    def test_numbers_have_no_gaps_and_failed_entries_use_none(self):
        self.spend(100)
        self.spend(0, code=400)
        self.spend(100)
        self.assertEqual(
            sorted(Expense.objects.values_list("number", flat=True)), [1, 2]
        )
