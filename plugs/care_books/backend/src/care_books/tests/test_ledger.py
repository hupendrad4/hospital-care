from datetime import date, timedelta
from decimal import Decimal

from care.emr.models import ChargeItem, ChargeItemDefinition, Encounter, Invoice
from care.emr.models.resource_category import ResourceCategory
from care.emr.resources.charge_item.apply_charge_item_definition import (
    apply_charge_item_definition,
)
from care.emr.resources.invoice.sync_items import sync_invoice_items
from care.utils.tests.base import CareAPITestBase
from care.utils.time_util import care_now
from care_payroll.models import Salary
from care_payroll.payroll import draft, finalise, lock_payroll, stamp
from model_bakery import baker

from care_books import gst, ledger
from care_books.models import Books, Category, ClosedMonth, Expense, Supplier
from care_books.tests.base import BooksFixtures, at, day

GSTIN = "27ABCDE1234F1Z5"


class Sales(BooksFixtures):
    """Real prices, charges and bills, so the tax is worked out by CARE itself."""

    def slug(self, name):
        return ChargeItemDefinition.calculate_slug_from_facility(
            self.facility.external_id, name.lower()
        )

    def priced(self, title, price, category="Medicines"):
        kind, _ = ResourceCategory.objects.get_or_create(
            facility=self.facility,
            title=category,
            defaults={
                "slug": self.slug(category),
                "resource_type": "charge_item_definition",
                "resource_sub_type": "other",
            },
        )
        return ChargeItemDefinition.objects.create(
            facility=self.facility,
            title=title,
            slug=self.slug(title),
            status="active",
            category=kind,
            price_components=[
                {"monetary_component_type": "base", "amount": str(price)}
            ],
        )

    def sell(self, definition, quantity=1, when=None, kind="amb", refund=False):
        """A final bill for one thing."""
        encounter = kind and baker.make(
            Encounter,
            facility=self.facility,
            patient=self.account.patient,
            encounter_class=kind,
            status="in_progress",
        )
        definition.refresh_from_db()
        item = apply_charge_item_definition(
            definition,
            self.account.patient,
            self.facility,
            encounter=encounter or None,
            account=self.account,
            quantity=Decimal(-quantity if refund else quantity),
            negative_allowed=refund,
        )
        item.status = "billed"
        item.save()
        invoice = Invoice(
            facility=self.facility,
            account=self.account,
            patient=self.account.patient,
            status="issued",
            number=f"A/{Invoice.objects.count()}",
            issue_date=when or at(day()),
            charge_items=[item.pk],
            is_refund=refund,
        )
        sync_invoice_items(invoice)
        invoice.save()
        ChargeItem.objects.filter(pk=item.pk).update(paid_invoice=invoice)
        return invoice

    def tax(self, *definitions, expect=200, by=None, **data):
        body = {
            "ids": [str(d.external_id) for d in definitions],
            "treatment": "taxed",
            "rate": "5",
            **data,
        }
        return self.send(by or self.boss, "post", "gst/items/", body, expect)

    def register(self):
        self.send(self.boss, "post", "gst/registration/", {"gstin": GSTIN})

    def month(self, date=None):
        return self.send(self.boss, "get", "gst/", {"month": f"{date or day():%Y-%m}"})


class GstTests(Sales, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()
        self.syrup = self.priced("Syrup", 100)
        self.bed = self.priced("Bed", 2000, "Rooms")

    def test_no_tax_without_a_gstin(self):
        self.tax(self.syrup, expect=400)
        self.tax(self.bed, treatment="exempt", rate="0")

    def test_tax_goes_on_the_bill(self):
        self.register()
        self.tax(self.syrup, code="3004")
        self.assertEqual(self.sell(self.syrup, 2).total_gross, 210)

    def tax_of(self, invoice):
        return invoice.total_gross - invoice.total_net

    def test_the_patient_can_pay_the_same_as_before(self):
        self.register()
        self.tax(self.syrup, same_total=True)
        invoice = self.sell(self.syrup, 10)
        self.assertEqual(invoice.total_gross, 1000)
        self.assertEqual(self.tax_of(invoice), Decimal("47.62"))
        # Taking the tax off again brings the first price back.
        self.tax(self.syrup, treatment="exempt", rate="0", same_total=True)
        self.assertEqual(self.sell(self.syrup, 1).total_gross, 100)

    def test_medicine_of_admitted_patients_has_no_tax(self):
        self.register()
        self.tax(self.syrup, not_admitted=True)
        self.assertEqual(self.sell(self.syrup, kind="imp").total_gross, 100)
        self.assertEqual(self.sell(self.syrup, kind="amb").total_gross, 105)
        self.assertEqual(self.sell(self.syrup, kind=None).total_gross, 105)

    def test_a_price_with_the_tax_inside_is_the_same_for_admitted_patients(self):
        self.register()
        for _ in range(2):
            self.tax(self.syrup, not_admitted=True, same_total=True)
            for kind in ("imp", "amb", None):
                bill = self.sell(self.syrup, 10, kind=kind)
                self.assertEqual(bill.total_gross, 1000, kind)
                self.assertEqual(self.tax_of(bill) > 0, kind != "imp")
        self.tax(self.syrup, treatment="exempt", rate="0", same_total=True)
        self.assertEqual(self.sell(self.syrup, kind="imp").total_gross, 100)

    def test_a_room_can_have_tax_for_admitted_patients(self):
        self.register()
        self.tax(self.bed)
        self.assertEqual(self.sell(self.bed, kind="imp").total_gross, 2100)

    def test_a_union_territory_has_its_own_tax(self):
        parts = gst.tax_parts(Decimal(5), "04", not_admitted=False)
        self.assertEqual([p["code"]["code"] for p in parts], ["cgst", "utgst"])
        self.assertEqual({p["factor"] for p in parts}, {"2.5"})

    def test_month(self):
        self.register()
        self.tax(self.syrup, code="3004")
        self.tax(self.bed, treatment="exempt", rate="0", code="9993")
        plain = self.priced("Plain", 300)
        self.sell(self.syrup, 10)
        self.sell(self.syrup, 2, refund=True)
        self.sell(self.bed)
        self.sell(plain)
        self.sell(self.bed, when=at(day(70)))
        found = self.month()
        totals = found["totals"]
        self.assertEqual((totals["value"], totals["tax"]), (3100, 40))
        self.assertEqual((totals["cgst"], totals["sgst"]), (20, 20))
        self.assertEqual(totals["exempt"], 2300)
        self.assertEqual([u["title"] for u in found["unsorted"]], ["Plain"])
        self.assertEqual(found["bills"]["bills"]["count"], 3)
        self.assertEqual(found["bills"]["refunds"]["count"], 1)
        self.assertEqual(
            {(c["code"], c["value"]) for c in found["codes"]},
            {("3004", 800), ("9993", 2000), ("", 300)},
        )

    def test_bill_numbers_gst_does_not_accept(self):
        self.bill("#INV-1-26")
        found = self.month()["bills"]
        self.assertEqual(
            (found["wrong_numbers"], found["wrong_example"]), (1, "#INV-1-26")
        )

    def buy(self, use="shared", tax=180, **extra):
        self.rent.gst_credit = use
        self.rent.save()
        return self.spend(1180, tax_amount=tax, bill_number="B1", **extra)

    def test_credit_for_what_was_bought(self):
        self.register()
        self.tax(self.syrup)
        self.sell(self.syrup, 10)
        self.sell(self.bed, 1)
        self.shop.gstin = GSTIN
        self.shop.save()
        self.buy(supplier=str(self.shop.external_id))
        credit = self.month()["credit"]
        # Two thirds of the sales have no tax, so two thirds goes back.
        self.assertEqual((credit["shared"], credit["given_back"]), (180, 120))
        self.rent.gst_credit = "full"
        self.rent.save()
        found = self.month()
        self.assertEqual(
            (found["credit"]["full"], found["credit"]["given_back"]), (180, 0)
        )
        self.assertEqual(found["to_pay"], 50 - 180)

    def test_no_credit_from_a_seller_without_gstin(self):
        self.register()
        self.buy(supplier=str(self.shop.external_id))
        found = self.month()
        self.assertEqual(found["credit"]["shared"], 0)
        self.assertEqual([r["tax"] for r in found["not_claimed"]], [180])

    def test_files_and_permissions(self):
        self.register()
        self.tax(self.syrup, code="3004")
        self.sell(self.syrup)
        files = self.send(self.clerk, "get", "gst/files/")["files"]
        self.assertIn("Taxable,5", files[0]["csv"])
        self.assertIn("3004,5", files[1]["csv"])
        self.assertNotIn("Private Name", str(files))
        self.send(self.nobody, "get", "gst/", code=403)
        self.send(self.clerk, "post", "gst/registration/", {"gstin": ""}, 403)
        self.tax(self.syrup, by=self.clerk, expect=403)

    def test_another_hospitals_price_is_not_touched(self):
        self.register()
        other = self.create_facility(user=self.create_user())
        self.syrup.facility = other
        self.syrup.save()
        self.tax(self.syrup, expect=409)


class LedgerTests(Sales, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()
        self.syrup = self.priced("Syrup", 100)

    def balances(self, last=None):
        rows = ledger.entries(self.facility, last or day())
        for row in rows:
            self.assertEqual(sum(row["lines"].values()), 0, row)
        found = ledger.balances(rows)
        self.assertEqual(sum(found.values()), 0)
        return {key: value for key, value in found.items() if value}

    def test_cash_is_the_cash_books_cash(self):
        self.receive(400, at(day(12)))
        self.set_up(start=day(5), opening=1000)
        self.receive(500, at(day(4)))
        self.receive(50, at(day(4)), is_credit_note=True)
        self.receive(700, method="ddpo")
        self.close(day(3))
        self.receive(30, at(day(4)))
        spent = self.spend(200, method="cash")
        self.spend(90, method="cash")
        self.send(self.clerk, "post", "bank/", {"kind": "to_bank", "amount": 300})
        self.count(day(1), total=1470, explanation="Ten short")
        expected = 1000 + 500 - 50 + 30 - 10 - 200 - 90 - 300
        found = self.balances()
        self.assertEqual(found["cash"], expected)
        self.assertEqual(found["cash_difference"], 10)
        self.assertEqual(found["bank"], 1000)
        # Paid before the bill, both before and after the accounts began.
        self.assertEqual(found["patients"], -(400 + 480 + 700))
        self.act(spent, "cancel", reason="Wrong")
        self.assertEqual(self.balances()["cash"], expected + 200)

    def test_cancelling_cash_of_a_closed_day(self):
        self.set_up(start=day(5), opening=1000)
        spent = self.spend(200, method="cash", date=str(day(2)))
        self.close(day(1))
        self.act(spent, "cancel", reason="Wrong")
        self.assertEqual(self.balances(day(1))["cash"], 800)
        now = self.balances()
        self.assertEqual(now["cash"], 1000)
        self.assertNotIn("suppliers", now)

    def test_bills_and_payments(self):
        self.set_up(start=day(5), opening=0)
        self.sell(self.syrup, 3, when=at(day(8)))
        self.sell(self.syrup, 10)
        self.receive(1100)
        found = self.balances()
        self.assertEqual(found["patients"], 200)
        self.assertEqual(found["income:Medicines"], -1000)
        # The bill from before is part of the opening balance, not of the income.
        self.assertEqual(found["capital"], -300)

    def test_whole_rupee_bills(self):
        self.set_up()
        invoice = self.sell(self.syrup, 1)
        Invoice.objects.filter(pk=invoice.pk).update(total_gross=Decimal("100.40"))
        self.assertEqual(self.balances()["rounding"], Decimal("-0.40"))

    def test_gst_on_both_sides(self):
        self.set_up(start=day())
        self.register()
        self.tax(self.syrup)
        self.sell(self.syrup, 10)
        self.sell(self.priced("Bed", 1000, "Rooms"))
        self.rent.gst_credit = Category.SHARED
        self.rent.save()
        self.shop.gstin = GSTIN
        self.shop.save()
        self.spend(
            1180, tax_amount=180, bill_number="1", supplier=str(self.shop.external_id)
        )
        found = self.balances()
        self.assertEqual(found["gst_out"], -50)
        self.assertEqual((found["gst_in"], found["gst_lost"]), (90, 90))
        self.assertEqual(found[f"cost:{self.rent.external_id}"], 1000)
        self.assertEqual(found["suppliers"], -1180)
        Books.objects.update(gstin="")
        self.assertEqual(self.balances()[f"cost:{self.rent.external_id}"], 1180)

    def salaries(self):
        """Last month final, with PF on."""
        month = (day().replace(day=1) - timedelta(days=1)).replace(day=1)
        nurse = self.member([])
        Salary.objects.create(
            facility=self.facility, user=nurse, amount=20000, start=date(2020, 1, 1)
        )
        settings = lock_payroll(self.facility)
        settings.statutory = {"pf": "2020-01"}
        settings.save()
        return month, lambda: finalise(
            self.facility, month, self.boss, stamp(draft(self.facility, month)[0])
        )

    def test_salaries_are_one_cost_only(self):
        month, close = self.salaries()
        self.set_up(start=month)
        pay = Category.objects.create(
            facility=self.facility, name="Salaries", posts_to="salaries_due"
        )
        body = {"category": str(pay.external_id), "date": str(ledger.month_end(month))}
        self.spend(18800, method="bank", **body)
        # Without payslips, what was paid is the cost.
        self.assertEqual(self.balances()[f"cost:{pay.external_id}"], 18800)
        close()
        found = self.balances()
        self.assertNotIn(f"cost:{pay.external_id}", found)
        self.assertNotIn("salaries_due", found)
        self.assertEqual(found["salaries"], 20000)
        # 1,200 from the person and the hospital each, 50 insurance, 500 charges.
        self.assertEqual((found["pf_due"], found["employer_cost"]), (-2950, 1750))

    def test_reports_agree(self):
        self.set_up(start=day(5), opening=1000)
        self.sell(self.syrup, 10)
        self.receive(400)
        self.spend(250)
        params = {"first": str(day(5)), "last": str(day())}
        found = self.send(self.clerk, "get", "ledger/", params)
        by = {row["key"]: row["closing"] for row in found["accounts"]}
        self.assertEqual(sum(by.values()), 0)
        self.assertEqual((by["cash"], by["patients"]), (1400, 600))
        self.assertEqual(found["received"], 400)
        one = self.send(
            self.clerk, "get", "ledger/account/", {**params, "key": "patients"}
        )
        self.assertEqual([x["balance"] for x in one["lines"]], [1000, 600])
        self.assertEqual(one["closing"], 600)
        text = self.send(self.clerk, "get", "ledger/journal/", params)["csv"]
        self.assertNotIn("Private Name", text)
        self.send(self.nobody, "get", "ledger/", code=403)

    # Typed entries and closed months

    def type(self, lines, when=None, code=200, by=None):
        return self.send(
            by or self.boss,
            "post",
            "ledger-entries/",
            {
                "date": str(when or day()),
                "note": "Bank loan",
                "lines": [
                    {"account": key, "debit": debit, "credit": credit}
                    for key, debit, credit in lines
                ],
            },
            code,
        )

    def test_typed_entries(self):
        self.set_up()
        loan = self.send(
            self.boss,
            "post",
            "ledger-accounts/",
            {"name": "Loan", "group": "liability"},
        )["key"]
        made = self.type([("bank", 5000, 0), (loan, 0, 5000)])
        self.assertEqual(self.balances()[loan], -5000)
        for wrong in (
            [("bank", 5000, 0), (loan, 0, 4000)],
            [("cash", 5000, 0), (loan, 0, 5000)],
            [("bank", 5000, 0), ("nothing", 0, 5000)],
            [("bank", 5000, 5000), (loan, 0, 0)],
        ):
            self.type(wrong, code=400)
        self.type([("bank", 1, 0), (loan, 0, 1)], by=self.clerk, code=403)
        self.type([("bank", 1, 0), (loan, 0, 1)], when=day(11), code=400)
        path = f"ledger-entries/{made['id']}/cancel/"
        self.send(self.boss, "post", path, {"reason": "Wrong"})
        self.assertNotIn(loan, self.balances())

    def test_a_closed_month_shows_what_changed_later(self):
        last = day().replace(day=1) - timedelta(days=1)
        month = {"month": f"{last:%Y-%m}"}
        self.set_up(start=last.replace(day=1))
        invoice = self.sell(self.syrup, 10, when=at(last))
        self.send(self.boss, "post", "ledger/close-month/", month)
        self.send(self.boss, "post", "ledger/close-month/", month, 409)
        self.send(
            self.boss, "post", "ledger/close-month/", {"month": f"{day():%Y-%m}"}, 400
        )
        self.type([("bank", 1, 0), ("capital", 0, 1)], when=last, code=409)
        changed = self.send(self.clerk, "get", "ledger/changed/", month)
        self.assertEqual(changed, {"accounts": [], "gst": None})
        Invoice.objects.filter(pk=invoice.pk).update(status="cancelled")
        ChargeItem.objects.filter(paid_invoice=invoice).update(paid_invoice=None)
        changed = self.send(self.clerk, "get", "ledger/changed/", month)
        self.assertEqual(
            {(r["name"], r["then"], r["now"]) for r in changed["accounts"]},
            {
                ("Medicines", -1000, 0),
                ("Patients and insurers: unpaid bills less advances", 1000, 0),
            },
        )
        self.assertEqual(changed["gst"]["value"], "0.00")
        self.send(self.boss, "post", "ledger/reopen-month/", {**month, "reason": "Fix"})
        self.send(self.clerk, "get", "ledger/changed/", month, 409)
        self.assertEqual(ClosedMonth.objects.count(), 1)

    def test_common_categories_know_what_they_pay(self):
        self.send(self.boss, "post", "categories/common/")
        found = dict(
            Category.objects.filter(facility=self.facility).values_list(
                "name", "posts_to"
            )
        )
        self.assertEqual(found["Salaries"], "salaries_due")
        self.assertEqual(found["Equipment and furniture"], "equipment")
        self.assertEqual(found["Rent"], "")

    def test_a_start_not_set_is_this_tax_year(self):
        self.assertEqual(ledger.year_start(date(2027, 2, 1)), date(2026, 4, 1))
        self.assertEqual(ledger.year_start(date(2026, 4, 1)), date(2026, 4, 1))
        self.spend(100, date=str(day()))
        self.assertEqual(self.balances()["suppliers"], -100)
        self.assertEqual(Expense.objects.count(), 1)
        self.assertEqual(Supplier.objects.count(), 1)
        self.assertTrue(care_now())
