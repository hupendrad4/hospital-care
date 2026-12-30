from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from time import sleep

from django.db import connections, transaction
from rest_framework.exceptions import ValidationError
from rest_framework.test import APITransactionTestCase

from care.emr.api.viewsets.scheduling.availability import lock_create_appointment
from care.emr.api.viewsets.scheduling.booking import TokenBookingViewSet
from care.emr.models import SchedulableResource, TokenBooking, TokenSlot
from care.emr.models.scheduling.schedule import Availability, Schedule
from care.utils.tests.base import CareAPITestBase
from care.utils.time_util import care_now


class BookingConcurrencyTests(APITransactionTestCase):
    """The first request has let go of the Redis lock but is not committed yet."""

    for _name in dir(CareAPITestBase):
        if _name.startswith("create_") or _name == "fake":
            locals()[_name] = getattr(CareAPITestBase, _name)

    def setUp(self):
        self.user = self.create_user()
        self.resource = SchedulableResource.objects.create(
            facility=self.create_facility(user=self.user),
            resource_type="practitioner",
            user=self.user,
        )
        now = care_now()
        schedule = Schedule.objects.create(
            resource=self.resource,
            name="OPD",
            valid_from=now,
            valid_to=now + timedelta(days=9),
        )
        availability = Availability.objects.create(
            schedule=schedule,
            name="OPD",
            slot_type="appointment",
            slot_size_in_minutes=20,
            tokens_per_slot=1,
            availability=[],
        )
        self.slot = TokenSlot.objects.create(
            resource=self.resource,
            availability=availability,
            start_datetime=now + timedelta(days=1),
            end_datetime=now + timedelta(days=1, minutes=20),
        )

    def together(self, step):
        """Run `step(0)` and `step(1)`; the second starts before the first commits."""
        first_is_through = Event()

        def run(number):
            try:
                with transaction.atomic():
                    if number:
                        first_is_through.wait(5)
                    step(number)
                    if not number:
                        first_is_through.set()
                        sleep(0.3)
                return True
            except ValidationError:
                return False
            finally:
                first_is_through.set()
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            return list(pool.map(run, range(2)))

    def test_one_place_is_not_given_twice(self):
        patients = [self.create_patient(), self.create_patient()]
        # As each request does: the slot is read before the lock.
        slots = [TokenSlot.objects.get(pk=self.slot.pk) for _ in patients]
        done = self.together(
            lambda n: lock_create_appointment(slots[n], patients[n], self.user, "")
        )
        self.assertEqual(done, [True, False])
        self.assertEqual(TokenBooking.objects.count(), 1)

    def test_a_removed_timetable(self):
        patient = self.create_patient()
        booking = lock_create_appointment(self.slot, patient, self.user, "")
        TokenSlot.objects.filter(pk=self.slot.pk).update(deleted=True)
        booking = TokenBooking.objects.get(pk=booking.pk)
        TokenBookingViewSet.cancel_appointment_handler(
            booking, {"reason": "cancelled"}, self.user
        )
        booking.refresh_from_db()
        self.assertEqual(booking.status, "cancelled")
        with self.assertRaises(ValidationError):
            lock_create_appointment(self.slot, patient, self.user, "")

    def test_cancelling_twice_frees_one_place(self):
        booking = lock_create_appointment(
            self.slot, self.create_patient(), self.user, ""
        )
        copies = [TokenBooking.objects.get(pk=booking.pk) for _ in range(2)]
        self.together(
            lambda n: TokenBookingViewSet.cancel_appointment_handler(
                copies[n], {"reason": "cancelled"}, self.user
            )
        )
        self.slot.refresh_from_db()
        self.assertEqual(self.slot.allocated, 0)
