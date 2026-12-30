import csv
import io
from datetime import timedelta

from care.emr.models import Account, ChargeItem, Invoice
from care.utils.tests.base import CareAPITestBase
from django.core.management import CommandError, call_command
from django.test import override_settings
from django.utils.timezone import localdate

from care_ambulance.models import CrewMember, Trip, TripPrice, Vehicle
from care_ambulance.tests.base import RUN, VIEW, AmbulanceFixtures
from care_ambulance.views import cell

TAX = {"monetary_component_type": "tax", "factor": "5"}


class ChargeTests(AmbulanceFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()

    def linked(self, km=23, visit=None):
        trip = self.run_trip(km=km)
        self.visit = visit or self.new_visit()
        self.do(trip, "link", {"encounter": str(self.visit.external_id)})
        return trip

    def money(self, trip):
        return self.send(self.desk, "get", f"trips/{trip}/")["money"]

    def charge(self, trip, amount="1060", code=200):
        return self.do(trip, "charge", {"amount": amount}, code)

    def test_the_amount(self):
        self.set_price()
        for km, amount in ((0, "800.00"), (10, "800.00"), (23, "1060.00")):
            self.assertEqual(self.money(self.run_trip(km=km))["amount"], amount)

    def test_tax_is_on_the_whole_amount_and_shown_before_pressing(self):
        self.set_price(components=[TAX])
        trip = self.linked()
        self.assertEqual(self.money(trip)["amount"], "1113.00")
        self.charge(trip, "1113.00")
        self.assertEqual(ChargeItem.objects.get().total_price, 1113)

    def test_asking_the_amount_saves_nothing(self):
        self.set_price()
        self.money(self.linked())
        self.assertFalse(Account.objects.exists() or ChargeItem.objects.exists())

    def test_a_trip_goes_on_the_bill_once(self):
        self.set_price()
        trip = self.linked()
        self.charge(trip)
        self.charge(trip, code=409)
        item = ChargeItem.objects.get()
        self.assertEqual(item.total_price, 1060)
        self.assertEqual(
            (item.encounter, item.patient), (self.visit, self.visit.patient)
        )
        self.assertEqual((item.status, item.created_by), ("billable", self.desk))
        self.assertIn("KL 01 A 1, 23 km", item.description)
        self.assertEqual(self.money(trip)["state"], "on_bill")
        self.do(trip, "link", {"encounter": None}, 409)
        self.do(trip, "reading", {"start": 1, "end": 2, "reason": "x"}, 409)

    def test_only_a_finished_trip_for_a_visit_here(self):
        self.set_price()
        trip = self.run_trip()
        self.assertEqual(self.money(trip)["state"], "to_collect")
        self.charge(trip, code=400)
        self.do(
            trip,
            "link",
            {"encounter": str(self.new_visit().external_id), "patient_only": True},
        )
        self.assertEqual(self.money(trip)["state"], "to_collect")
        self.charge(trip, code=400)
        self.charge(self.new_trip(), code=409)
        self.assertFalse(ChargeItem.objects.exists())

    def test_a_visit_cancelled_after_linking(self):
        self.set_price()
        trip = self.linked()
        self.visit.status = "entered_in_error"
        self.visit.save()
        self.charge(trip, code=409)

    def test_a_patient_who_has_gone_home_can_be_charged(self):
        self.set_price()
        self.charge(self.linked(visit=self.new_visit(status="discharged")))

    def test_an_amount_that_changed_is_not_charged(self):
        self.set_price()
        trip = self.linked()
        self.charge(trip, "1000", 409)
        self.assertFalse(ChargeItem.objects.exists())

    def test_a_new_price_does_not_change_old_trips(self):
        price = self.set_price()
        trip = self.linked()
        TripPrice.objects.filter(pk=price.pk).update(per_km=99)
        definition = price.charge_definition
        definition.price_components = [
            {"monetary_component_type": "base", "amount": "5000"}
        ]
        definition.save()
        self.charge(trip)
        self.assertEqual(ChargeItem.objects.get().total_price, 1060)

    def test_correcting_the_distance_keeps_the_old_price(self):
        price = self.set_price()
        trip = self.linked()
        TripPrice.objects.filter(pk=price.pk).update(per_km=99, included_km=1)
        price.charge_definition.price_components = [
            {"monetary_component_type": "base", "amount": "5000"}
        ]
        price.charge_definition.save()
        body = {"start": 1000, "end": 1030, "reason": "Typed wrong"}
        money = self.do(trip, "reading", body)["money"]
        self.assertEqual(money["amount"], "1200.00")
        self.assertEqual(money["note"], "₹800 for up to 10 km, then 20 km at ₹20")
        self.assertEqual(self.row(trip).amount, 1200)

    def test_without_a_price(self):
        trip = self.linked()
        self.assertIsNone(self.money(trip)["amount"])
        self.charge(trip, code=400)
        self.set_price()
        self.assertEqual(self.money(trip)["amount"], "1060.00")
        self.charge(trip)

    def test_charging_needs_both_permissions(self):
        self.set_price()
        trip = self.linked()
        half = self.member([VIEW, RUN])
        self.do(trip, "charge", {"amount": "1060"}, 403, by=half)
        self.charge(trip)
        self.do(trip, "uncharge", {"reason": "x"}, 403, by=half)
        self.do(trip, "cancel", {"reason": "x"}, 403, by=half)

    def test_taking_it_off_the_bill(self):
        self.set_price()
        trip = self.linked()
        self.charge(trip)
        self.do(trip, "uncharge", {"reason": "Wrong visit"})
        self.assertEqual(ChargeItem.objects.get().status, "aborted")
        self.do(trip, "uncharge", {"reason": "Again"}, 409)
        self.charge(trip)
        self.assertEqual(
            sorted(ChargeItem.objects.values_list("status", flat=True)),
            ["aborted", "billable"],
        )

    def bill(self, status):
        item = ChargeItem.objects.get()
        invoice = Invoice.objects.create(
            facility=self.facility,
            patient=item.patient,
            account=item.account,
            status=status,
            charge_items=[item.pk],
        )
        ChargeItem.objects.update(status="billed", paid_invoice=invoice)
        return invoice

    def test_cancelling_a_finished_trip_takes_the_charge_back(self):
        self.set_price()
        trip = self.linked()
        self.charge(trip)
        invoice = self.bill("draft")
        self.do(trip, "cancel", {"reason": "Entered twice"})
        self.assertEqual(ChargeItem.objects.get().status, "aborted")
        invoice.refresh_from_db()
        self.assertEqual(invoice.charge_items, [])
        self.assertEqual(self.row(trip).status, "cancelled")

    def test_a_final_bill_stops_cancelling(self):
        self.set_price()
        trip = self.linked()
        self.charge(trip)
        self.bill("issued")
        self.do(trip, "cancel", {"reason": "x"}, 409)
        self.do(trip, "uncharge", {"reason": "x"}, 409)
        self.assertEqual(ChargeItem.objects.get().status, "billed")
        self.assertEqual(self.row(trip).status, "finished")

    def test_setting_prices(self):
        item = self.set_price().charge_definition
        body = {
            "kind": "hearse",
            "charge_definition": str(item.external_id),
            "included_km": 5,
            "per_km": "12.50",
        }
        self.send(self.boss, "post", "prices/", body)
        self.send(self.boss, "post", "prices/", {**body, "per_km": "-1"}, 400)
        prices = {
            p["kind"]: p for p in self.send(self.boss, "get", "prices/")["prices"]
        }
        self.assertEqual(prices["hearse"]["per_km"], "12.50")
        self.assertIsNone(prices["advanced"]["item"])
        self.send(self.boss, "post", "prices/", {"kind": "hearse"})
        self.assertEqual(TripPrice.objects.count(), 1)

    def test_a_price_item_of_another_hospital(self):
        item = self.set_price().charge_definition
        item.facility = self.create_facility(user=self.create_user())
        item.save()
        body = {"kind": "hearse", "charge_definition": str(item.external_id)}
        self.send(self.boss, "post", "prices/", body, 404)


class HistoryTests(AmbulanceFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()
        self.set_price()
        self.today = {"first": str(localdate()), "last": str(localdate())}

    def test_totals_count_each_trip_once(self):
        self.run_trip()
        waiting = self.run_trip(km=5)
        billed = self.run_trip(km=10)
        for trip in (waiting, billed):
            visit = self.new_visit()
            self.do(trip, "link", {"encounter": str(visit.external_id)})
        self.do(billed, "charge", {"amount": "800"})
        self.do(self.call(), "cancel", {"reason": "Not needed"})
        self.call()
        found = self.send(self.desk, "get", "history/", self.today)
        self.assertEqual(
            found["totals"],
            {
                "count": 4,
                "finished": 3,
                "cancelled": 1,
                "km": 38,
                "response_minutes": 0,
                "no_price": 0,
                "on_bill": "800.00",
                "not_on_bill": "800.00",
                "to_collect": "1060.00",
            },
        )
        self.assertEqual(len(found["results"]), 4)
        old = {"first": "2020-01-01", "last": "2020-01-02"}
        self.assertEqual(self.send(self.desk, "get", "history/", old)["results"], [])
        self.send(
            self.desk, "get", "history/", {**self.today, "first": "2020-01-01"}, 400
        )

    def test_a_spreadsheet_does_not_run_what_a_caller_said(self):
        trip = self.call(
            caller_name="=1+1",
            pickup=" @SUM(A1)",
            patient_name="-2",
            kind="to_hospital",
        )
        self.assign(trip)
        self.run_trip(trip)
        response = self.send(self.desk, "get", "history/export/", self.today)
        self.assertIn("attachment", response["Content-Disposition"])
        text = response.content.decode().removeprefix("\ufeff")
        row = next(csv.DictReader(io.StringIO(text)))
        self.assertEqual(row["Caller"], "'=1+1")
        self.assertEqual(row["From"], "'@SUM(A1)")
        self.assertEqual(row["Patient"], "'-2")
        self.assertTrue(row["Phone"].startswith("'+91"))
        self.assertEqual((row["Km"], row["Amount"]), ("23", "1060.00"))
        for bad in ("=a", "+a", "-a", "@a", "\ta", "\r=a", " =a"):
            self.assertTrue(cell(bad).startswith("'"))
        self.assertEqual((cell("a=b"), cell(None), cell(0)), ("a=b", "", "0"))


class DemoTests(AmbulanceFixtures, CareAPITestBase):
    def test_the_demo_can_be_repeated(self):
        self.build()
        for name in ("care-staff", "care-lab-ajith", "care-nurse-jincy"):
            user = self.member()
            user.username = name
            user.save()
        CrewMember.objects.all().delete()
        args = ("load_ambulance_demo", "--facility", str(self.facility.external_id))
        out = io.StringIO()
        with self.assertRaises(CommandError), override_settings(DEBUG=False):
            call_command(*args)
        with override_settings(DEBUG=True):
            call_command(*args, stdout=out)
            counts = [m.objects.count() for m in (Vehicle, CrewMember, Trip, TripPrice)]
            call_command(*args, stdout=out)
        self.assertEqual(
            counts,
            [m.objects.count() for m in (Vehicle, CrewMember, Trip, TripPrice)],
        )
        self.assertEqual(counts[1:], [3, 7, 4])
        self.assertEqual(
            out.getvalue().splitlines(),
            [
                "4 vehicles, 3 crew, 4 prices, 7 trips added",
                "4 vehicles, 3 crew, 4 prices, 0 trips added",
            ],
        )
        board = self.send(self.desk, "get", "board/")
        self.assertEqual(
            [len(board[k]) for k in ("waiting", "active", "ahead")], [2, 1, 1]
        )
        today = localdate()
        history = self.send(
            self.desk,
            "get",
            "history/",
            {"first": str(today - timedelta(days=9)), "last": str(today)},
        )
        self.assertEqual(history["totals"]["finished"], 2)
        self.assertFalse(ChargeItem.objects.exists())
