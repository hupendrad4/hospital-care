from datetime import timedelta
from decimal import Decimal
from unittest import skipUnless
from unittest.mock import patch

from care.emr.models.charge_item import ChargeItem
from care.emr.models.charge_item_definition import ChargeItemDefinition
from care.emr.models.invoice import Invoice
from care.emr.models.payment_reconciliation import PaymentReconciliation
from care.emr.models.resource_category import ResourceCategory
from care.emr.models.scheduling import TokenBooking
from care.emr.models.scheduling.schedule import Availability, Schedule
from care.emr.models.scheduling.token import Token
from care.security.permissions.token import TokenPermissions
from care.utils.tests.base import CareAPITestBase
from care.utils.time_util import care_now
from django.apps import apps
from django.utils.timezone import localdate

from care_opd import fees, opd
from care_opd.permissions import OpdPermissions
from care_opd.tests.test_opd import DESK, PHONE, OpdFixtures

TAKE = OpdPermissions.can_take_opd_fee.name


class FeeTests(OpdFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.reception = self.member([*DESK, TAKE])
        self.place = self.timetable_with_fee(self.asha)

    def timetable_with_fee(self, doctor, amount="550"):
        place = self.timetable(doctor, places=50)
        place.availability = [
            {"day_of_week": day, "start_time": "00:00:00", "end_time": "23:59:00"}
            for day in range(7)
        ]
        place.slot_size_in_minutes = 1439
        place.save()
        category = ResourceCategory.objects.create(
            facility=self.facility,
            title="OPD",
            slug=f"f-{self.facility.external_id}-opd-{doctor.pk}",
            resource_type="charge_item_definition",
            resource_sub_type="other",
        )
        self.price = ChargeItemDefinition.objects.create(
            facility=self.facility,
            title="Consultation",
            slug=f"f-{self.facility.external_id}-fee-{doctor.pk}",
            status="active",
            category=category,
            price_components=[{"monetary_component_type": "base", "amount": amount}],
        )
        Schedule.objects.filter(pk=place.schedule_id).update(
            charge_item_definition=self.price
        )
        return place

    def come(self, status=200, **more):
        return self.post(
            "walk_in",
            {
                "doctor": str(self.asha.external_id),
                "phone_number": PHONE,
                "partial_id": str(self.patient.external_id)[:5],
                "pay_first": True,
                **more,
            },
            status,
        )

    def test_fee_when_the_day_is_full_or_over(self):
        place = Availability.objects.get(schedule__resource=self.asha)
        # The doctor does not sit on this weekday: no free place at all today.
        place.availability = [
            {**x, "day_of_week": (localdate().weekday() + 1) % 7}
            for x in place.availability[:1]
        ]
        place.save()
        first = self.ask()
        self.assertEqual((first["label"], first["due"]), (None, 550))
        self.assertTrue(self.pay(first["booking"])["paid"])
        booking = TokenBooking.objects.get(external_id=first["booking"])
        slot = booking.token_slot
        # Taken, so that nobody can book it from outside.
        self.assertEqual(slot.allocated, place.tokens_per_slot)
        self.assertEqual(localdate(slot.start_datetime), localdate())
        self.assertLessEqual(slot.start_datetime, slot.end_datetime)
        # An old timetable is not used.
        Schedule.objects.filter(pk=place.schedule_id).update(
            valid_to=care_now() - timedelta(days=2)
        )
        self.patient = self.person("Ravi Das", "+919000000125")
        other = self.come(
            phone_number="+919000000125", partial_id=str(self.patient.external_id)[:5]
        )
        self.assertEqual(other, {"label": "OP-2", "fee": False, "paid": False})

    def ask(self):
        self.login(self.reception)
        return self.come()

    def pay(self, booking, status=200, **data):
        return self.post(
            f"bookings/{booking}/pay",
            {"method": "cash", "amount": "550", **data},
            status,
        )

    def test_no_number_before_paying(self):
        asked = self.ask()
        self.assertIsNone(asked["label"])
        self.assertEqual(Decimal(str(asked["due"])), 550)
        self.assertEqual(Token.objects.count(), 0)
        row = self.today()[0]
        self.assertEqual(row["state"], "expected")
        self.assertEqual(row["fee"]["state"], "due")
        self.assertEqual(Invoice.objects.count(), 0)

    def test_cash_makes_a_paid_bill_and_joins_the_queue(self):
        done = self.pay(self.ask()["booking"])
        self.assertTrue(done["paid"])
        self.assertTrue(done["label"])
        bill = Invoice.objects.get()
        self.assertEqual((bill.status, bill.total_gross), ("balanced", 550))
        self.assertEqual(bill.created_by, self.reception)
        money = PaymentReconciliation.objects.get()
        self.assertEqual((money.method, money.amount), ("cash", 550))
        self.assertEqual(money.created_by, self.reception)
        self.assertEqual(money.target_invoice, bill)
        item = ChargeItem.objects.get()
        self.assertEqual(item.status, "paid")
        # A second visit within the free days is found by this date.
        self.assertIsNotNone(item.paid_on)
        self.assertEqual(bill.charge_items_copy[0]["status"], "paid")
        row = self.today()[0]
        self.assertEqual((row["state"], row["fee"]["state"]), ("waiting", "paid"))

    def test_upi_with_its_number(self):
        self.pay(self.ask()["booking"], method="upi", reference="4123")
        money = PaymentReconciliation.objects.get()
        self.assertEqual((money.method, money.reference_number), ("ddpo", "4123"))

    def test_pressed_twice(self):
        booking = self.ask()["booking"]
        first = self.pay(booking)
        self.assertEqual(self.pay(booking)["label"], first["label"])
        self.assertEqual(PaymentReconciliation.objects.count(), 1)
        self.assertEqual(Invoice.objects.count(), 1)
        self.assertEqual(Token.objects.count(), 1)

    def test_amount_on_an_old_screen(self):
        booking = self.ask()["booking"]
        self.pay(booking, 409, amount="500")
        self.assertEqual(PaymentReconciliation.objects.count(), 0)
        self.assertEqual(Invoice.objects.count(), 0)
        self.assertEqual(Token.objects.count(), 0)

    def test_pay_later_keeps_the_place_and_the_debt(self):
        booking = self.ask()["booking"]
        label = self.post(f"bookings/{booking}/arrive")["label"]
        self.assertEqual(self.today()[0]["fee"]["state"], "due")
        self.assertEqual(self.pay(booking)["label"], label)
        self.assertEqual(self.today()[0]["fee"]["state"], "paid")
        self.assertEqual(Token.objects.count(), 1)

    def test_who_comes_back_to_a_paid_visit(self):
        """Paid, then closed the window: asking again gives the number."""
        booking = self.ask()["booking"]
        with patch.object(opd, "give_token", side_effect=opd.Conflict):
            self.pay(booking, 409)
        self.assertEqual(PaymentReconciliation.objects.count(), 0)
        self.pay(booking)
        self.assertEqual(PaymentReconciliation.objects.count(), 1)

    def test_bill_made_at_the_billing_desk(self):
        booking = self.ask()["booking"]
        item = ChargeItem.objects.get()
        bill = Invoice.objects.create(
            facility=self.facility,
            patient=item.patient,
            account=item.account,
            status="draft",
            charge_items=[item.pk, 999999],
        )
        ChargeItem.objects.update(status="billed", paid_invoice=bill)
        self.pay(booking, 400)
        Invoice.objects.update(charge_items=[item.pk])
        self.pay(booking)
        self.assertEqual(Invoice.objects.get().status, "balanced")

    def test_no_fee_no_question(self):
        Schedule.objects.update(charge_item_definition=None)
        given = self.ask()
        self.assertTrue(given["label"])
        self.assertFalse(given["fee"])

    def test_who_may_take_money(self):
        booking = self.ask()["booking"]
        self.login(self.member([*DESK]))
        self.pay(booking, 403)
        with patch("rest_framework.views.set_rollback"):
            self.post(f"online_fees/{booking}/start", status=403)
        # Without the right the old way stays: a token, and the fee is paid elsewhere.
        self.assertTrue(self.come()["label"])
        # The right alone does not open another hospital, nor bills in general.
        self.login(self.member([TokenPermissions.can_write_token.name, TAKE]))
        self.pay(booking, 403)
        self.login(self.reception)
        response = self.client.get(
            f"/api/v1/facility/{self.facility.external_id}/invoice/"
        )
        self.assertEqual(response.status_code, 403)

    def test_other_hospital(self):
        booking = self.ask()["booking"]
        other = self.new_facility()
        self.login(self.member([*DESK, TAKE], other))
        response = self.client.post(
            self.url(f"bookings/{booking}/pay", other),
            {"method": "cash", "amount": "550"},
            format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_list_does_not_ask_the_database_per_patient(self):
        self.pay(self.ask()["booking"])
        with self.assertNumQueries(2):
            fees.fees_of([b for _, _, b, _ in opd.todays([self.asha])])

    def test_without_the_accounts_add_on_nothing_is_offered(self):
        with patch.object(apps, "is_installed", return_value=False):
            self.assertIsNone(fees.upi_of(self.facility))
            self.assertIsNone(fees.company())

    @skipUnless(apps.is_installed("care_books"), "needs the accounts add-on")
    def test_upi_id_comes_from_the_accounts(self):
        from care_books.models import Books

        self.login(self.reception)
        url = self.url("config")
        self.assertIsNone(self.client.get(url).json()["upi"])
        Books.objects.create(facility=self.facility, upi_id="care@bank")
        self.assertEqual(
            self.client.get(url).json()["upi"],
            {"id": "care@bank", "name": self.facility.name},
        )

    @skipUnless(apps.is_installed("care_books"), "needs the accounts add-on")
    def test_payment_company(self):
        from care_books.tests.test_online import KEYS, Company

        company = Company()
        with (
            patch.dict("os.environ", KEYS),
            patch("care_books.cashfree.requests.request", company),
            patch("care_books.gateway.PAUSE", timedelta(0)),
            # These steps have no transaction of their own, only the test's has one.
            patch("rest_framework.views.set_rollback"),
            self.settings(DEBUG=True),
        ):
            booking = self.ask()["booking"]
            link = self.post(f"online_fees/{booking}/start")
            self.assertTrue(link["url"].startswith("https://payments.example/"))
            # The same code when the window is opened again.
            self.assertEqual(self.post(f"online_fees/{booking}/start"), link)
            self.assertFalse(self.post(f"online_fees/{booking}/check")["paid"])
            self.assertEqual(Token.objects.count(), 0)
            company.pay()
            done = self.post(f"online_fees/{booking}/check")
            self.assertTrue(done["paid"])
            self.assertTrue(done["label"])
            again = self.post(f"online_fees/{booking}/check")
            self.assertEqual(again["label"], done["label"])
            # Another patient opens the code and then pays cash.
            self.patient = self.person("Ravi Das", "+919000000124")
            other = self.post(
                "walk_in",
                {
                    "doctor": str(self.asha.external_id),
                    "phone_number": "+919000000124",
                    "partial_id": str(self.patient.external_id)[:5],
                    "pay_first": True,
                },
            )["booking"]
            self.post(f"online_fees/{other}/start")
            with self.captureOnCommitCallbacks(execute=True):
                self.pay(other)
            last = list(company.links.values())[-1]
            self.assertEqual(last["link_status"], "CANCELLED")
            self.assertEqual(PaymentReconciliation.objects.count(), 2)
        self.assertEqual(
            set(PaymentReconciliation.objects.values_list("amount", flat=True)), {550}
        )
        self.assertEqual(
            set(Invoice.objects.values_list("status", flat=True)), {"balanced"}
        )
