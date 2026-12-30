from datetime import timedelta

from care.utils.tests.base import CareAPITestBase
from care.utils.time_util import care_now
from django.db import IntegrityError, transaction
from django.utils.timezone import localdate

from care_ambulance.models import STEPS, CrewMember, Trip, TripCrew, Vehicle
from care_ambulance.tests.base import AmbulanceFixtures


class TripCase(AmbulanceFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()


class OverlapTests(TripCase):
    def test_a_vehicle_or_person_cannot_be_on_two_trips(self):
        self.new_trip(helper=self.helper)
        second = self.call()
        self.assign(second, 409, driver=self.other_driver)
        self.assign(second, 409, van=self.other_van)
        # A helper on one trip cannot drive or help on another.
        self.assign(
            second,
            409,
            van=self.other_van,
            driver=self.other_driver,
            helper=self.helper,
        )
        self.assign(second, van=self.other_van, driver=self.other_driver)

    def test_a_driver_cannot_be_the_helper_on_another_trip(self):
        self.new_trip()
        self.assign(
            self.call(),
            409,
            van=self.other_van,
            driver=self.other_driver,
            helper=self.driver,
        )

    def test_one_trip_may_start_when_another_ends(self):
        self.new_trip(start=2, hours=1)
        self.new_trip(start=4, hours=1)
        self.assign(self.call(), 409, start=2.5, hours=3)

    def test_an_open_trip_does_not_block_a_booking_for_tomorrow(self):
        now = self.new_trip()
        self.step(now, "left", 1000)
        tomorrow = self.call(wanted_at=(self.now + timedelta(days=1)).isoformat())
        self.assign(tomorrow, start=23, hours=2)

    def test_a_booking_for_tomorrow_does_not_block_a_trip_now(self):
        self.new_trip(start=24)
        self.run_trip()

    def test_a_trip_that_is_late_still_holds_its_vehicle_and_crew(self):
        late = self.new_trip()
        self.step(late, "left", 1000)
        self.make_late(late)
        next_trip = self.call()
        for wrong in ({"driver": self.other_driver}, {"van": self.other_van}):
            answer = self.do(next_trip, "assign", self.plan(**wrong), 409)
            self.assertIn("still out", answer["detail"])
        # A plan for later is fine, but it cannot leave before the first is back.
        self.assign(next_trip, start=1)
        self.step(next_trip, "left", 1000, 409)
        for step in ("reached", "picked_up", "arrived"):
            self.step(late, step)
        self.step(late, "finished", 1010)
        self.step(next_trip, "left", 1010)

    def test_a_late_trip_can_always_be_finished(self):
        late = self.new_trip(start=0.001, hours=1)
        self.step(late, "left", 1000)
        self.new_trip(start=1.5)
        # The next booking has already begun when the vehicle comes back.
        row = self.row(late)
        Trip.objects.filter(pk=row.pk).update(left_at=self.now - timedelta(hours=9))
        for step in ("reached", "picked_up", "arrived"):
            self.step(late, step)
        self.step(late, "finished", 1010)

    def test_leaving_early_may_not_run_into_the_trip_before(self):
        self.new_trip(start=1, hours=1)
        later = self.new_trip(start=3)
        self.step(later, "left", 1000, 409)
        self.assertEqual(self.row(later).status, "assigned")

    def test_the_time_back_can_change_unless_it_meets_the_next_trip(self):
        trip = self.new_trip(hours=2)
        self.new_trip(start=5)
        until = {"until": (care_now() + timedelta(hours=4)).isoformat()}
        self.do(trip, "until", until)
        until = {"until": (care_now() + timedelta(hours=6)).isoformat()}
        self.do(trip, "until", until, 409)
        self.assertEqual(
            self.row(trip).until, self.row(trip).crew.get(job="driver").until
        )

    def test_an_ended_trip_frees_the_vehicle(self):
        trip = self.new_trip(hours=5)
        self.step(trip, "left", 1000)
        self.do(trip, "cancel", {"reason": "Not needed", "odometer": 1004})
        self.van.refresh_from_db()
        self.assertEqual(self.van.odometer, 1004)
        self.new_trip()

    def test_the_database_itself_refuses_overlaps(self):
        first = self.row(self.new_trip())
        second = self.row(self.new_trip(van=self.other_van, driver=self.other_driver))
        crew = second.crew.get()
        for change in (
            lambda: Trip.objects.filter(pk=second.pk).update(vehicle=self.van),
            lambda: TripCrew.objects.filter(pk=crew.pk).update(user=self.driver),
        ):
            with self.assertRaises(IntegrityError), transaction.atomic():
                change()
        # Planned apart, but both on the road.
        for row in (first, second):
            Trip.objects.filter(pk=row.pk).update(status="left")
            row.crew.update(out=True)
        later = {
            "start": self.now + timedelta(days=2),
            "until": self.now + timedelta(days=3),
        }
        for change in (
            lambda: Trip.objects.filter(pk=second.pk).update(vehicle=self.van, **later),
            lambda: TripCrew.objects.filter(pk=crew.pk).update(
                user=self.driver, **later
            ),
            lambda: Trip.objects.filter(pk=first.pk).update(vehicle=None),
            lambda: Trip.objects.filter(pk=first.pk).update(
                odometer_start=10, odometer_end=9
            ),
        ):
            with self.assertRaises(IntegrityError), transaction.atomic():
                change()

    def test_a_person_working_in_two_hospitals_is_still_one_person(self):
        self.new_trip()
        far = self.create_facility(user=self.create_user())
        far.refresh_from_db()
        root = far.default_internal_organization
        self.attach_role_facility_organization_user(
            root, self.driver, self.create_role_with_permissions([])
        )
        self.new_crew(user=self.driver, facility=far)
        van = self.new_vehicle("FAR", facility=far)
        desk = self.member(["can_run_ambulance_desk"], root)
        trip = self.send(desk, "post", "trips/", self.call_data(), facility=far)["id"]
        self.send(
            desk,
            "post",
            f"trips/{trip}/assign/",
            self.plan(van=van),
            409,
            facility=far,
        )


class AssignTests(TripCase):
    def test_changing_the_assignment(self):
        trip = self.new_trip(helper=self.helper)
        self.assign(trip, 409, van=self.other_van)
        self.assign(trip, van=self.other_van, driver=self.other_driver, change=True)
        self.assertEqual(
            [c.user for c in self.row(trip).crew.all()], [self.other_driver]
        )
        self.new_trip(helper=self.helper)
        self.step(trip, "left", 1000)
        self.assign(trip, 409, van=self.other_van, change=True)

    def test_who_may_drive(self):
        trip = self.call()
        self.assign(trip, 400, driver=self.helper)
        self.assign(trip, 400, driver=self.looker)
        self.assign(trip, 400, helper=self.driver)
        CrewMember.objects.filter(user=self.driver).update(
            licence_until=localdate() - timedelta(days=1)
        )
        self.assign(trip, 400)

    def test_someone_who_left_the_hospital_cannot_be_sent(self):
        self.driver.is_active = False
        self.driver.save()
        self.assign(self.call(), 400)

    def test_an_expired_vehicle_needs_a_reason(self):
        Vehicle.objects.filter(pk=self.van.pk).update(insurance_until=localdate())
        trip = self.call(wanted_at=(self.now + timedelta(days=2)).isoformat())
        # Good today, but not on the day of the trip.
        plan = self.plan(start=47)
        error = self.do(trip, "assign", plan, 400)
        self.assertIn("insurance", str(error))
        self.do(trip, "assign", {**plan, "expired_reason": "No other vehicle"})
        self.assertEqual(self.row(trip).expired_reason, "No other vehicle")

    def test_papers_that_ran_out_after_assigning(self):
        trip = self.new_trip()
        Vehicle.objects.filter(pk=self.van.pk).update(
            fitness_until=localdate() - timedelta(days=1)
        )
        mine = self.send(self.driver, "get", "mine/")["live"][0]
        self.assertTrue(mine["needs_reason"])
        self.step(trip, "left", 1000, 400)
        self.step(trip, "left", 1000, expired_reason="Emergency")

    def test_a_vehicle_being_serviced(self):
        path = f"vehicles/{self.van.external_id}/state/"
        self.send(self.desk, "post", path, {"state": "servicing"}, 400)
        self.send(self.desk, "post", path, {"state": "servicing", "reason": "Oil"})
        trip = self.call()
        self.assign(trip, 409)
        self.assign(trip, start=24)
        self.step(trip, "left", 1000, 409)
        self.send(self.desk, "post", path, {"state": "available"})
        self.step(trip, "left", 1000)
        self.send(
            self.desk, "post", path, {"state": "out_of_use", "reason": "Crash"}, 409
        )

    def test_choices_say_why_something_cannot_be_used(self):
        self.new_trip()
        Vehicle.objects.filter(pk=self.other_van.pk).update(
            insurance_until=localdate() - timedelta(days=1),
            service_due=localdate() + timedelta(days=5),
            pollution_until=None,
        )
        until = (care_now() + timedelta(hours=1)).isoformat()
        found = self.send(
            self.desk, "get", f"trips/{self.call()}/choices/", {"until": until}
        )
        van, other = found["vehicles"]
        self.assertIn("on another trip", van["busy"])
        self.assertIsNone(other["busy"])
        self.assertEqual(
            other["papers"],
            {
                "expired": ["insurance_until"],
                "soon": ["service_due"],
                "missing": ["pollution_until"],
            },
        )
        crew = {c["id"]: c for c in found["crew"]}
        self.assertTrue(crew[str(self.driver.external_id)]["busy"])
        self.assertFalse(crew[str(self.helper.external_id)]["may_drive"])


class StepTests(TripCase):
    def test_steps_only_go_in_order(self):
        trip = self.call()
        self.step(trip, "left", 1000, 409)
        self.assign(trip)
        self.step(trip, "reached", code=409)
        self.step(trip, "left", 1000)
        # Pressing twice does not do two steps.
        self.step(trip, "left", 1000, 409)
        self.step(trip, "reached")
        self.step(trip, "arrived", code=409)
        self.step(trip, "picked_up")
        self.step(trip, "arrived")
        done = self.step(trip, "finished", 1023)
        self.assertEqual(done["km"], 23)
        self.assertTrue(all(done["times"].values()))
        self.assertEqual(done["response_minutes"], 0)
        self.assertEqual(
            [e["what"] for e in done["events"]],
            list(STEPS),
        )
        self.step(trip, "finished", 1023, 409)

    def test_response_time_is_from_call_to_patient(self):
        trip = self.new_trip()
        self.step(trip, "left", 1000)
        Trip.objects.update(requested_at=care_now() - timedelta(minutes=17))
        self.assertEqual(self.step(trip, "reached")["response_minutes"], 17)
        ahead = self.call(wanted_at=(self.now + timedelta(hours=5)).isoformat())
        self.assign(ahead, van=self.other_van, driver=self.other_driver)
        self.step(ahead, "left", 1000)
        self.assertIsNone(self.step(ahead, "reached")["response_minutes"])

    def test_the_odometer_never_goes_backwards(self):
        trip = self.new_trip()
        self.step(trip, "left", code=400)
        self.step(trip, "left", 999, 400)
        self.step(trip, "left", 10_000, 400)
        self.step(trip, "left", 1005)
        for step in ("reached", "picked_up", "arrived"):
            self.step(trip, step)
        self.step(trip, "finished", 1004, 400)
        self.step(trip, "finished", 1005)
        self.van.refresh_from_db()
        self.assertEqual(self.van.odometer, 1005)
        self.step(self.new_trip(), "left", 1004, 400)

    def test_correcting_a_mistyped_reading(self):
        first, second = self.run_trip(km=10), self.run_trip(km=10)
        body = {"start": 1010, "end": 1300, "reason": "Typed wrong"}
        self.do(first, "reading", body, 400)
        self.do(second, "reading", {**body, "start": 1009}, 400)
        self.do(second, "reading", {**body, "end": 1005}, 400)
        self.assertEqual(self.do(second, "reading", body)["km"], 290)
        self.van.refresh_from_db()
        self.assertEqual(self.van.odometer, 1300)

    def test_correcting_the_first_reading_while_out(self):
        trip = self.new_trip()
        self.step(trip, "left", 1900)
        self.do(trip, "reading", {"start": 999, "reason": "Typed wrong"}, 400)
        self.do(trip, "reading", {"start": 1009, "reason": "Typed wrong"})
        self.assertEqual(self.row(trip).odometer_start, 1009)

    def test_taking_back_a_step(self):
        trip = self.new_trip()
        self.step(trip, "left", 1000)
        self.do(trip, "undo", {"reason": "Mistake"}, 409)
        self.step(trip, "reached")
        self.do(trip, "undo", {"reason": "Mistake"}, 403, by=self.driver)
        self.assertEqual(self.do(trip, "undo", {"reason": "Mistake"})["status"], "left")
        self.assertIsNone(self.row(trip).reached_at)

    def test_cancelling_needs_a_reason(self):
        trip = self.call()
        self.do(trip, "cancel", {"reason": " "}, 400)
        self.do(trip, "cancel", {"reason": "Caller rang back"})
        self.do(trip, "cancel", {"reason": "Again"}, 409)
        self.assign(trip, 409)


class CallTests(TripCase):
    def test_what_a_call_needs(self):
        self.call(400, caller_phone="12345")
        self.call(400, pickup="")
        self.call(400, kind="transfer")
        self.call(400, wanted_at=(self.now - timedelta(hours=1)).isoformat())
        self.call(400, vehicle="x")
        home = self.row(self.call(kind="home", pickup="", drop="Home"))
        self.assertEqual((home.pickup, home.drop), ("Our Hospital", "Home"))

    def test_correcting_a_call(self):
        wanted = self.now + timedelta(days=1)
        trip = self.call(wanted_at=wanted.isoformat())
        path = f"trips/{trip}/"
        data = self.call_data(
            pickup="New place", wanted_at=wanted.replace(second=0).isoformat()
        )
        self.assertEqual(self.send(self.desk, "put", path, data)["pickup"], "New place")
        self.assign(trip, start=23)
        self.send(self.desk, "put", path, {**data, "wanted_at": None}, 409)
        self.send(self.desk, "put", path, data)

    def test_the_board_is_sorted_by_urgency_and_age(self):
        soon = (self.now + timedelta(minutes=30)).isoformat()
        far = (self.now + timedelta(days=1)).isoformat()
        order = [
            self.call(urgency="routine"),
            self.call(urgency="urgent", wanted_at=soon),
            self.call(urgency="urgent"),
            self.call(urgency="emergency"),
            self.call(urgency="emergency"),
            self.call(urgency="emergency", wanted_at=far),
        ]
        board = self.send(self.desk, "get", "board/")
        self.assertEqual(
            [t["id"] for t in board["waiting"]],
            [order[3], order[4], order[2], order[1], order[0]],
        )
        self.assertEqual([t["id"] for t in board["ahead"]], [order[5]])

    def test_a_booked_trip_moves_up_when_it_must_leave(self):
        trip = self.call(wanted_at=(self.now + timedelta(hours=5)).isoformat())
        self.assign(trip, start=0.5, hours=8)
        board = self.send(self.desk, "get", "board/")
        self.assertEqual([t["id"] for t in board["active"]], [trip])
        self.assertEqual(board["ahead"], [])

    def test_the_board_shows_what_each_vehicle_does(self):
        trip = self.new_trip()
        self.step(trip, "left", 1000)
        self.make_late(trip)
        self.new_trip(van=self.other_van, driver=self.other_driver, start=3)
        board = self.send(self.desk, "get", "board/")
        van, other = board["vehicles"]
        self.assertEqual((van["trip"]["id"], van["trip"]["late"]), (trip, True))
        self.assertIsNone(other["trip"])
        self.assertIsNotNone(other["next"])

    def test_the_board_does_not_ask_the_database_for_every_trip(self):
        self.new_trip(helper=self.helper)
        self.client.force_authenticate(self.desk)
        with self.assertNumQueries(FewerThan(25)):
            self.client.get(self.url("board/"))
        for _ in range(8):
            self.call()
        with self.assertNumQueries(FewerThan(25)):
            self.client.get(self.url("board/"))


class FewerThan(int):
    def __eq__(self, other):
        return other < int(self)

    __hash__ = int.__hash__
