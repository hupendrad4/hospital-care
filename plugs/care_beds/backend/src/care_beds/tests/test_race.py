from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from care.emr.models import FacilityLocationEncounter
from care.utils.tests.base import CareAPITestBase
from django.db import connections
from rest_framework.test import APIClient, APITransactionTestCase

from care_beds.models import BedBooking
from care_beds.tests.base import BedFixtures


class RaceTests(BedFixtures, APITransactionTestCase):
    """Real, separate connections, as when two people press the button together."""

    for _name in dir(CareAPITestBase):
        if _name.startswith(("create_", "attach_")) or _name == "fake":
            locals()[_name] = getattr(CareAPITestBase, _name)

    def setUp(self):
        super().setUp()
        self.build()

    def race(self, calls):
        barrier = Barrier(len(calls))

        def run(call):
            client = APIClient()
            client.force_authenticate(user=self.nurse)
            try:
                barrier.wait()
                return client.post(
                    self.url(call[0]), call[1], format="json"
                ).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(len(calls)) as pool:
            return sorted(pool.map(run, calls))

    def test_two_people_booking_one_bed(self):
        path = f"beds/{self.bed.external_id}/book/"
        codes = self.race([(path, self.booking_data()) for _ in range(4)])
        self.assertEqual(codes, [200, 409, 409, 409])
        self.assertEqual(BedBooking.objects.count(), 1)

    def test_two_patients_given_one_bed(self):
        path = f"beds/{self.bed.external_id}/assign/"
        patients = [self.new_encounter(f"P{n}") for n in range(4)]
        codes = self.race([(path, {"encounter": str(p.external_id)}) for p in patients])
        self.assertEqual(codes, [200, 409, 409, 409])
        self.assertEqual(FacilityLocationEncounter.objects.count(), 1)
