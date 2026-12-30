from datetime import datetime, timedelta
from decimal import Decimal

from care.emr.models import Account, ChargeItem, Encounter, FacilityLocationEncounter
from care.emr.models.inventory_item import InventoryItem
from care.emr.models.invoice import Invoice
from care.emr.models.payment_reconciliation import PaymentReconciliation
from care.emr.models.product import Product
from care.emr.models.product_knowledge import ProductKnowledge
from care.utils.tests.base import CareAPITestBase
from care.utils.time_util import care_now
from care_beds.tests.base import BedFixtures
from care_theatre.models import SurgeryCase
from django.utils.timezone import localdate, make_aware
from model_bakery import baker

from care_reports.models import StockLevel

DAY = datetime(2026, 5, 10).date()


def at(day, hour=12, minute=0):
    return make_aware(datetime.combine(day, datetime.min.time())) + timedelta(
        hours=hour, minutes=minute
    )


class ReportTestBase(BedFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()
        Encounter.objects.all().delete()
        self.boss = self.member(
            [
                "can_view_hospital_report",
                "can_view_money_report",
                "can_view_stock_report",
                "can_set_stock_level",
            ]
        )
        self.client.force_authenticate(self.boss)

    def url(self, path):
        return f"/api/care_reports/facility/{self.facility.external_id}/{path}"

    def get(self, path, code=200, **params):
        response = self.client.get(self.url(path), params)
        self.assertEqual(response.status_code, code, response.content)
        return response.json()

    def summary(self, first=DAY, last=DAY, **kwargs):
        return self.get("summary/", first=first, last=last, **kwargs)


class ActivityTests(ReportTestBase):
    def visit(self, kind="imp", status="in_progress", start=None, end=None, **kwargs):
        encounter = self.new_encounter()
        encounter.encounter_class, encounter.status = kind, status
        encounter.period = {"start": (start or at(DAY)).isoformat()}
        if end:
            encounter.period["end"] = end.isoformat()
        for name, value in kwargs.items():
            setattr(encounter, name, value)
        encounter.save()
        return encounter

    def test_visits_are_counted_by_kind_on_the_hospitals_own_day(self):
        self.visit(start=at(DAY, 0, 1))
        self.visit(start=at(DAY, 23, 59))
        self.visit(start=at(DAY, -1))
        self.visit(start=at(DAY, 24))
        self.visit("obsenc")
        self.visit("amb")
        self.visit("emer")
        self.visit(status="cancelled")
        self.visit(status="planned")
        totals = self.summary()["activity"]["totals"]
        self.assertEqual(
            (totals["admissions"], totals["outpatients"], totals["emergencies"]),
            (3, 1, 1),
        )

    def test_a_discharge_is_counted_once_with_stay_and_deaths(self):
        history = {
            "history": [
                {"status": "discharged", "moved_at": str(at(DAY, 10))},
                {"status": "completed", "moved_at": str(at(DAY + timedelta(days=1)))},
            ]
        }
        began = at(DAY - timedelta(days=2), 10)
        self.visit(status="completed", start=began, status_history=history)
        self.visit(
            status="discharged",
            start=at(DAY - timedelta(days=4)),
            end=at(DAY),
            hospitalization={"discharge_disposition": "exp"},
        )
        self.visit("amb", "completed", end=at(DAY))
        report = self.summary(DAY, DAY + timedelta(days=1))["activity"]
        self.assertEqual([d["discharges"] for d in report["days"]], [2, 0])
        self.assertEqual(report["totals"]["deaths"], 1)
        self.assertEqual(report["totals"]["average_stay_days"], 3.0)

    def test_surgeries_and_patients_in_beds(self):
        encounter = self.visit()
        for status, end in (("completed", at(DAY)), ("cancelled", at(DAY))):
            baker.make(
                SurgeryCase,
                facility=self.facility,
                encounter=encounter,
                patient=encounter.patient,
                surgeon=self.nurse,
                status=status,
                actual_end=end,
            )
        FacilityLocationEncounter.objects.bulk_create(
            [
                FacilityLocationEncounter(
                    location=self.bed,
                    encounter=encounter,
                    status="completed",
                    start_datetime=at(DAY, 9),
                    end_datetime=at(DAY + timedelta(days=1), 9),
                )
            ]
        )
        days = self.summary(DAY, DAY + timedelta(days=1))["activity"]["days"]
        self.assertEqual([d["surgeries"] for d in days], [1, 0])
        self.assertEqual([d["patients_in_beds"] for d in days], [1, 0])

    def test_beds_now(self):
        self.bed.operational_status = "H"
        self.bed.save()
        beds = self.summary()["beds"]
        self.assertEqual((beds["total"], beds["cleaning"], beds["free"]), (2, 1, 1))
        self.assertEqual(beds["categories"][0]["name"], "General")


class MoneyTests(ReportTestBase):
    def setUp(self):
        super().setUp()
        self.accounts = [self.account(name) for name in ("One", "Two")]

    def account(self, name):
        return baker.make(
            Account,
            facility=self.facility,
            patient=self.create_patient(name=name, year_of_birth=1980),
        )

    def bill(self, amount, status="issued", account=0, when=None):
        return baker.make(
            Invoice,
            facility=self.facility,
            account=self.accounts[account],
            patient=self.accounts[account].patient,
            status=status,
            total_gross=amount,
            issue_date=when or at(DAY),
        )

    def pay(self, amount, account=0, when=None, **kwargs):
        return baker.make(
            PaymentReconciliation,
            **{
                "facility": self.facility,
                "account": self.accounts[account],
                "status": "active",
                "outcome": "complete",
                "reconciliation_type": "payment",
                "method": "cash",
                "issuer_type": "patient",
                "amount": amount,
                "payment_datetime": when or at(DAY),
                **kwargs,
            },
        )

    def test_only_final_bills_and_real_payments_count(self):
        self.bill(1000)
        self.bill(500, "balanced")
        self.bill(9000, "draft")
        self.bill(9000, "cancelled")
        self.bill(70, when=at(DAY, 24))
        self.pay(800)
        self.pay(300, method="debc", issuer_type="insurer")
        self.pay(100, is_credit_note=True)
        self.pay(104999, status="entered_in_error")
        self.pay(5000, outcome="queued")
        self.pay(400, reconciliation_type="adjustment")
        report = self.summary()["money"]
        self.assertEqual(
            report["totals"], {"billed": 1500, "collected": 1000, "refunded": 100}
        )
        self.assertEqual(
            {m["name"]: m["amount"] for m in report["methods"]},
            {"cash": 700, "debc": 300},
        )
        self.assertEqual(
            {m["name"]: m["amount"] for m in report["sources"]},
            {"patient": 700, "insurer": 300},
        )

    def test_payment_without_a_time_uses_the_day_it_was_entered(self):
        row = self.pay(50)
        PaymentReconciliation.objects.filter(pk=row.pk).update(payment_datetime=None)
        today = localdate()
        totals = self.summary(today, today)["money"]["totals"]
        self.assertEqual(totals["collected"], 50)

    def test_unpaid_is_per_patient_account_and_leaves_out_drafts(self):
        self.bill(1000)
        self.bill(9000, "draft")
        self.pay(400)
        self.pay(250, account=1)
        now = self.summary()["money"]["now"]
        self.assertEqual((now["unpaid"], now["unpaid_accounts"]), (600, 1))
        self.assertEqual(now["advance"], 250)
        self.assertEqual(now["most_owed"][0]["patient"], "One")

    def test_services_add_up_to_what_was_billed(self):
        invoice = self.bill(1000)
        for title, price in (("X-ray", 700), ("Dressing", 200)):
            baker.make(
                ChargeItem,
                facility=self.facility,
                patient=invoice.patient,
                account=invoice.account,
                title=title,
                status="billed",
                paid_invoice=invoice,
                total_price=price,
            )
        rows = self.summary()["money"]["services"]
        self.assertEqual(
            [(r["name"], r["amount"]) for r in rows],
            [("X-ray", 700), ("Dressing", 200), (None, 100)],
        )

    def test_other_hospitals_are_left_out(self):
        other = self.create_facility(user=self.create_user())
        row = self.bill(1000)
        Invoice.objects.filter(pk=row.pk).update(facility=other)
        self.assertEqual(self.summary()["money"]["totals"]["billed"], 0)


class StockTests(ReportTestBase):
    def setUp(self):
        super().setUp()
        self.store = self.location("Store", form="ro", mode="kind")
        self.gloves = baker.make(ProductKnowledge, name="Gloves", slug="gloves")

    def batch(self, quantity, days=400, knowledge=None):
        return InventoryItem.objects.create(
            location=self.store,
            status="active",
            net_content=quantity,
            product=baker.make(
                Product,
                facility=self.facility,
                product_knowledge=knowledge or self.gloves,
                status="active",
                batch={"lot_number": f"L{days}"},
                expiration_date=care_now() + timedelta(days=days),
            ),
        )

    def level(self, minimum, code=200, product=None):
        data = {
            "product": str((product or self.gloves).external_id),
            "location": str(self.store.external_id),
            "minimum": minimum,
        }
        response = self.client.post(self.url("stock/level/"), data, format="json")
        self.assertEqual(response.status_code, code, response.content)

    def item(self):
        return self.get("stock/")["items"][0]

    def test_batches_count_together_and_expired_ones_do_not(self):
        self.batch(5)
        self.batch(7, days=30)
        self.batch(100, days=-3)
        report = self.get("stock/")
        self.assertEqual(report["items"][0]["quantity"], "12")
        self.assertEqual(
            [(b["lot_number"], b["expired"]) for b in report["expiring"]],
            [("L-3", True), ("L30", False)],
        )

    def test_low_and_empty(self):
        row = self.batch(5)
        self.assertEqual(self.item()["state"], "enough")
        self.level(5)
        self.level(6)
        self.assertEqual((self.item()["state"], self.item()["minimum"]), ("low", "6"))
        self.level(None)
        self.assertEqual(self.item()["state"], "enough")
        row.net_content = 0
        row.save()
        self.assertEqual(self.item()["state"], "none")

    def test_a_level_needs_a_real_item_and_a_real_number(self):
        self.batch(5)
        self.level(-1, 400)
        self.level(5, 404, baker.make(ProductKnowledge, name="Else", slug="else"))
        self.assertFalse(StockLevel.objects.exists())


class AccessTests(ReportTestBase):
    def test_each_part_needs_its_own_permission(self):
        for slug, has, hasnt in (
            ("can_view_hospital_report", "beds", "money"),
            ("can_view_money_report", "money", "beds"),
        ):
            self.client.force_authenticate(self.member([slug]))
            report = self.summary()
            self.assertIn(has, report)
            self.assertNotIn(hasnt, report)
            self.get("stock/", 403)
        self.client.force_authenticate(self.member(["can_view_stock_report"]))
        self.get("stock/")
        self.summary(code=403)
        response = self.client.post(self.url("stock/level/"), {}, format="json")
        self.assertEqual(response.status_code, 403)

    def test_others_and_other_hospitals_are_refused(self):
        for user in (self.nurse, self.looker, self.reception):
            self.client.force_authenticate(user)
            for path in ("config/", "summary/", "stock/"):
                self.get(path, 403)
        self.client.force_authenticate(self.boss)
        other = self.create_facility(user=self.create_user())
        url = f"/api/care_reports/facility/{other.external_id}/summary/"
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_dates_are_checked(self):
        for first, last in ((DAY, DAY - timedelta(days=1)), ("nonsense", DAY)):
            self.summary(first, last, code=400)
        self.summary(DAY - timedelta(days=366), DAY, code=400)
        self.assertEqual(
            len(self.summary(DAY - timedelta(365), DAY)["money"]["days"]), 366
        )
        self.assertEqual(Decimal(self.get("summary/")["money"]["totals"]["billed"]), 0)
