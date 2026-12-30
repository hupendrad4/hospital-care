from io import StringIO

from care.utils.tests.base import CareAPITestBase
from django.core.management import CommandError, call_command
from django.test import override_settings

from care_books.books import collected
from care_books.models import BankMove, Books, CashCount, ExpensePayment
from care_books.tests.base import ENTER, BooksFixtures, at, day


class CashTests(BooksFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()
        self.set_up()

    def move(self, amount, kind="to_bank", code=200, **extra):
        return self.send(
            self.clerk, "post", "bank/", {"kind": kind, "amount": amount, **extra}, code
        )

    def test_what_cash_should_be_there(self):
        self.receive(500, at(day(10), 0))
        self.receive(9000, at(day(11), 23, 59))
        self.receive(60, is_credit_note=True)
        self.receive(700, method="debc")
        self.receive(700, reconciliation_type="adjustment")
        self.spend(200, method="cash")
        self.spend(200, method="bank")
        self.move(300)
        self.move(50, "from_bank")
        book = self.cash()["open"]
        self.assertEqual(
            {k: book[k] for k in ("opening", "received", "refunds", "spent")},
            {"opening": 1000, "received": 440, "refunds": 60, "spent": 200},
        )
        self.assertEqual((book["to_bank"], book["from_bank"]), (300, 50))
        self.assertEqual(book["expected"], 990)

    def test_the_day_ends_at_midnight_in_india(self):
        self.receive(10, at(day(1), 23, 59))
        self.receive(5, at(day(1), 24, 0))
        self.assertEqual(self.cash(last=day(1))["open"]["received"], 10)
        self.assertEqual(self.cash()["open"]["received"], 15)

    def test_counting_by_note_with_a_difference_explained(self):
        notes = {"500": 1, "100": 4, "10": 9}
        self.count(notes=notes, code=400)
        self.count(notes=notes, total=None, code=400)
        count = self.send(
            self.clerk,
            "post",
            "cash/count/",
            {
                "last": str(day()),
                "expected": 1000,
                "notes": notes,
                "other": "2.5",
                "explanation": "Change given wrongly",
            },
        )
        self.assertEqual((count["counted"], count["difference"]), (992.5, -7.5))
        self.assertEqual(count["notes"], {**notes, "other": "2.5"})
        self.count(total=990, code=409)

    def test_an_unexplained_difference_or_an_old_amount_is_refused(self):
        self.count(total=990, code=400)
        self.count(total=990, explanation="  ", code=400)
        self.send(
            self.clerk,
            "post",
            "cash/count/",
            {"last": str(day()), "expected": 5, "total": 5},
            409,
        )
        self.assertEqual(CashCount.objects.count(), 0)

    def test_someone_else_confirms(self):
        count = self.count()
        self.assertTrue(self.cash()["own_count"])
        self.assertIsNone(self.cash()["open"])
        self.confirm(count, by=self.clerk, code=403)
        self.confirm(count, by=self.member([ENTER]), code=403)
        done = self.confirm(count)
        self.assertEqual(done["status"], "confirmed")
        self.confirm(count, by=self.second, code=409)

    def test_late_cash_entries_go_to_the_next_open_day(self):
        self.close(day(1))
        late = self.spend(100, method="cash", date=str(day(2)))
        self.assertEqual(late["moved_to"], str(day()))
        self.assertEqual(late["payments"][0]["entered_date"], str(day(2)))
        self.assertEqual(self.move(10, date=str(day(3)))["moved_to"], str(day()))
        # Only cash is locked.
        self.assertIsNone(self.spend(100, method="upi", date=str(day(2)))["moved_to"])
        self.assertEqual(self.cash()["open"]["expected"], 890)
        self.close()
        self.assertEqual(self.spend(5, method="cash")["moved_to"], str(day(-1)))

    def test_cancelling_cash_of_a_closed_day_leaves_that_day_alone(self):
        expense = self.spend(100, method="cash", date=str(day(1)))
        move = self.move(300, date=str(day(1)))
        count = self.close(day(1))
        self.assertEqual(count["counted"], 600)
        self.act(expense, "cancel", reason="Not ours")
        self.send(
            self.clerk, "post", f"bank/{move['id']}/cancel/", {"reason": "Not taken"}
        )
        self.assertEqual(ExpensePayment.objects.get().reversed_on, day())
        self.assertEqual(BankMove.objects.get().reversed_on, day())
        book = self.cash()["open"]
        self.assertEqual((book["spent"], book["to_bank"]), (-100, -300))
        self.assertEqual(book["expected"], 1000)
        saved = self.cash()["counts"][0]
        self.assertEqual((saved["spent"], saved["expected"]), (100, 600))

    def test_a_late_payment_shows_beside_the_snapshot_and_is_counted_once(self):
        kept = self.receive(500, at(day(2)))
        self.close(day(2))
        self.receive(200, at(day(2), 23))
        kept.method = "debc"
        kept.save()
        found = self.cash(last=day(1))
        saved = found["counts"][0]
        self.assertEqual((saved["received"], saved["changed"]), (500, -300))
        self.assertEqual((found["open"]["late"], found["open"]["received"]), (-300, 0))
        self.assertEqual(found["open"]["expected"], 1200)
        self.close(day(1))
        found = self.cash()
        self.assertEqual((found["open"]["late"], found["open"]["expected"]), (0, 1200))
        self.assertEqual([c["changed"] for c in found["counts"]], [0, -300])
        self.assertEqual(collected(self.facility, day(2), day(2)), 700)

    def test_reopening_needs_a_reason_and_the_manager(self):
        first = self.close(day(2))
        second = self.close(day(1))
        self.reopen(second, reason=" ", code=400)
        self.reopen(second, by=self.clerk, code=403)
        self.reopen(first, code=409)
        done = self.reopen(second)
        self.assertEqual((done["status"], done["reopen_reason"]), ("reopened", "Wrong"))
        self.assertIsNone(self.spend(5, method="cash", date=str(day(1)))["moved_to"])
        self.assertEqual(self.cash()["open"]["first"], str(day(1)))
        self.close(day(1))
        self.assertEqual(len(self.cash()["counts"]), 3)

    def test_an_unconfirmed_count_can_be_sent_back(self):
        count = self.count()
        self.reopen(count, by=self.member([ENTER]), code=403)
        self.reopen(count, by=self.clerk)
        self.count()

    def test_cash_from_before_the_book_began_never_touches_it(self):
        old = self.spend(100, method="cash", date=str(day(15)))
        self.close(day(1))
        self.act(old, "cancel", reason="Wrong")
        self.assertIsNone(ExpensePayment.objects.get().reversed_on)
        late = self.spend(70, method="cash", date=str(day(15)))
        self.assertIsNone(late["moved_to"])
        self.assertIsNone(self.move(40, date=str(day(15)))["moved_to"])
        self.assertEqual(self.cash()["open"]["expected"], 1000)

    def test_a_change_of_settings_leaves_a_trace(self):
        self.set_up(limit=500)
        self.set_up(limit=None)
        self.set_up(limit=None)
        changes = self.send(self.boss, "get", "config/")["changes"]
        self.assertEqual(len(changes), 3)
        self.assertEqual(
            (changes[0]["from"]["approval_limit"], changes[0]["to"]["approval_limit"]),
            ("500.00", None),
        )
        self.assertEqual(self.send(self.clerk, "get", "config/")["changes"], [])

    def test_the_upi_id_on_bills(self):
        def save(code=200, **extra):
            body = {"approval_limit": None, "cash_start": None, **extra}
            return self.send(self.boss, "post", "config/settings/", body, code)

        self.assertEqual(self.send(self.biller, "get", "upi/")["id"], "")
        save(upi_id=" hospital.main@okbank ", upi_name="City Hospital")
        paid_to = {"id": "hospital.main@okbank", "name": "City Hospital", "gstin": ""}
        self.assertEqual(self.send(self.biller, "get", "upi/"), paid_to)
        self.send(self.nobody, "get", "upi/", code=403)
        for wrong in ("hospital", "a@b&am=1", "x y@bank", "city@bank.com"):
            save(400, upi_id=wrong)
        # A screen that does not know the field must not clear it.
        save()
        self.assertEqual(self.send(self.biller, "get", "upi/"), paid_to)
        self.assertEqual(
            self.send(self.boss, "get", "config/")["changes"][0]["to"]["upi_id"],
            "hospital.main@okbank",
        )
        save(upi_id="")
        self.assertEqual(self.send(self.biller, "get", "upi/")["id"], "")

    def test_the_start_is_fixed_once_cash_is_counted(self):
        self.set_up(opening=2000)
        self.assertEqual(self.close()["opening"], 2000)
        self.set_up(opening=1, code=409)
        self.set_up(opening=2000, limit=50)

    def test_the_cash_book_waits_for_its_start(self):
        self.set_up(start=day())
        self.send(
            self.boss,
            "post",
            "config/settings/",
            {"approval_limit": None, "cash_start": None},
        )
        self.assertEqual(self.cash(), {"started": False})
        self.count(code=400)

    def test_the_demo_can_be_repeated(self):
        Books.objects.all().delete()
        options = {"facility": str(self.facility.external_id)}
        with self.assertRaises(CommandError):
            call_command("load_books_demo", **options)
        self.receive(700, at(day(3)))
        said = []
        with override_settings(DEBUG=True):
            for _ in range(2):
                out = StringIO()
                call_command("load_books_demo", stdout=out, **options)
                said.append(out.getvalue().strip())
        self.assertEqual(
            said,
            [
                "9 expenses added, cash book started",
                "0 expenses added, the sample is already there",
            ],
        )
        book = self.cash()
        self.assertEqual([c["difference"] for c in book["counts"]], [-10, 0])
        # 20000 + 700, less food, laundry, the deposit, 10 short, and food today.
        self.assertEqual(book["open"]["expected"], 11700)
        waiting = self.send(self.clerk, "get", "expenses/waiting/")["expenses"]
        self.assertEqual([e["amount"] for e in waiting], [68000])
