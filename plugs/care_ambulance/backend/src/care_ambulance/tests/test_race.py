from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from care.emr.models import ChargeItem
from care.utils.tests.base import CareAPITestBase
from django.db import connections
from rest_framework.test import APIClient, APITransactionTestCase

from care_ambulance.models import Trip, TripCrew, TripEvent
from care_ambulance.tests.base import AmbulanceFixtures


class RaceTests(AmbulanceFixtures, APITransactionTestCase):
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
            client.force_authenticate(user=self.desk)
            try:
                barrier.wait()
                return client.post(
                    self.url(call[0]), call[1], format="json"
                ).status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(len(calls)) as pool:
            return sorted(pool.map(run, calls))

    def test_dispatchers_racing_for_one_vehicle(self):
        crew = [self.driver, self.other_driver, self.new_crew(), self.new_crew()]
        codes = self.race(
            [
                (f"trips/{self.call()}/assign/", self.plan(driver=driver))
                for driver in crew
            ]
        )
        self.assertEqual(codes, [200, 409, 409, 409])
        self.assertEqual(Trip.objects.filter(status="assigned").count(), 1)

    def test_dispatchers_racing_for_one_person(self):
        vans = [self.van, self.other_van, self.new_vehicle("3"), self.new_vehicle("4")]
        codes = self.race(
            [(f"trips/{self.call()}/assign/", self.plan(van=van)) for van in vans]
        )
        self.assertEqual(codes, [200, 409, 409, 409])
        self.assertEqual(TripCrew.objects.count(), 1)

    def test_crews_in_the_opposite_order_do_not_wait_for_each_other(self):
        third = self.new_crew()
        for _ in range(5):
            trips = [self.call(), self.call()]
            codes = self.race(
                [
                    (
                        f"trips/{trips[0]}/assign/",
                        self.plan(driver=self.driver, helper=third),
                    ),
                    (
                        f"trips/{trips[1]}/assign/",
                        self.plan(self.other_van, driver=third, helper=self.driver),
                    ),
                ]
            )
            self.assertEqual(codes, [200, 409])
            for trip in trips:
                self.do(trip, "cancel", {"reason": "Next round"})

    def test_two_trips_leaving_with_one_vehicle(self):
        # Planned apart, then both pressed at once.
        trips = [self.new_trip(start=n * 3 + 0.01, hours=2) for n in range(2)]
        codes = self.race(
            [(f"trips/{t}/step/", {"step": "left", "odometer": 1000}) for t in trips]
        )
        self.assertEqual(codes, [200, 409])

    def test_one_step_pressed_twice(self):
        trip = self.new_trip()
        self.step(trip, "left", 1000)
        codes = self.race([(f"trips/{trip}/step/", {"step": "reached"})] * 4)
        self.assertEqual(codes, [200, 409, 409, 409])
        self.assertEqual(TripEvent.objects.filter(what="reached").count(), 1)

    def test_one_trip_charged_twice(self):
        self.set_price()
        trip = self.run_trip()
        visit = self.new_visit()
        self.do(trip, "link", {"encounter": str(visit.external_id)})
        codes = self.race([(f"trips/{trip}/charge/", {"amount": "1060"})] * 4)
        self.assertEqual(codes, [200, 409, 409, 409])
        self.assertEqual(ChargeItem.objects.count(), 1)
