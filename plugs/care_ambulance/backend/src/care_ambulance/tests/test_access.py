import json
from datetime import timedelta

from care.utils.tests.base import CareAPITestBase
from django.utils.timezone import localdate

from care_ambulance.models import CrewMember, Trip, Vehicle, VehicleLog
from care_ambulance.tests.base import MANAGE, RUN, VIEW, AmbulanceFixtures


class AccessTests(AmbulanceFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()

    def test_config_needs_a_permission_or_a_place_in_the_crew(self):
        self.send(self.member(), "get", "config/", code=403)
        for user, own in ((self.looker, False), (self.driver, True)):
            config = self.send(user, "get", "config/")
            self.assertEqual(config["permissions"]["own"], own)

    def test_who_may_do_what(self):
        trip = self.call()
        van = self.van.external_id
        for user, method, path in (
            (self.looker, "post", "trips/"),
            (self.looker, "get", f"trips/{trip}/"),
            (self.looker, "get", f"trips/{trip}/choices/"),
            (self.looker, "post", f"trips/{trip}/assign/"),
            (self.looker, "post", f"trips/{trip}/step/"),
            (self.looker, "post", f"trips/{trip}/cancel/"),
            (self.looker, "post", f"trips/{trip}/link/"),
            (self.looker, "post", f"trips/{trip}/charge/"),
            (self.looker, "post", f"vehicles/{van}/state/"),
            (self.looker, "post", f"vehicles/{van}/equipment/"),
            (self.looker, "get", "visits/"),
            (self.looker, "get", "history/"),
            (self.looker, "get", "history/export/"),
            (self.looker, "get", "mine/"),
            (self.boss, "get", "history/"),
            (self.boss, "get", f"trips/{trip}/"),
            (self.desk, "get", "vehicles/"),
            (self.desk, "post", "vehicles/"),
            (self.desk, "put", f"vehicles/{van}/"),
            (self.desk, "delete", f"vehicles/{van}/"),
            (self.desk, "get", "crew/"),
            (self.desk, "post", "crew/"),
            (self.desk, "delete", f"crew/{self.driver.external_id}/"),
            (self.desk, "get", "prices/"),
            (self.desk, "post", "prices/"),
            (self.driver, "get", "board/"),
        ):
            with self.subTest(path=path):
                self.send(user, method, path, {}, 403)

    def test_names_phones_and_places_are_hidden_on_the_board(self):
        self.new_trip()
        self.call()
        for user, sees in ((self.desk, True), (self.looker, False), (self.boss, False)):
            text = json.dumps(self.send(user, "get", "board/"))
            for secret in ("Private", "90000"):
                self.assertEqual(secret in text, sees)

    def test_crew_only_see_and_move_their_own_trip(self):
        mine = self.new_trip(helper=self.helper)
        other = self.new_trip(van=self.other_van, driver=self.other_driver)
        for person in (self.driver, self.helper):
            live = self.send(person, "get", "mine/")["live"]
            self.assertEqual([t["id"] for t in live], [mine])
            self.assertEqual(live[0]["caller_name"], "Private Caller")
            self.step(other, "left", 1000, 403, by=person)
            self.send(person, "get", f"trips/{other}/", code=403)
        answer = self.step(mine, "left", 1000, by=self.driver)
        self.assertNotIn("money", answer)
        self.step(mine, "reached", by=self.helper)
        for what in ("cancel", "assign", "link", "charge", "until", "reading"):
            self.do(mine, what, {"reason": "x"}, 403, by=self.driver)

    def test_crew_taken_off_a_trip_lose_it(self):
        trip = self.new_trip()
        self.assign(trip, driver=self.other_driver, change=True)
        self.assertEqual(self.send(self.driver, "get", "mine/")["live"], [])
        self.step(trip, "left", 1000, 403, by=self.driver)
        self.step(trip, "left", 1000, by=self.other_driver)

    def test_crew_who_left_the_hospital_lose_access(self):
        trip = self.new_trip()
        self.driver.facilityorganizationuser_set.all().delete()
        self.send(self.driver, "get", "mine/", code=403)
        self.step(trip, "left", 1000, 403, by=self.driver)

    def test_crew_lose_sight_of_a_trip_some_time_after_it_ends(self):
        trip = self.run_trip()
        self.assertEqual(len(self.send(self.driver, "get", "mine/")["ended"]), 1)
        Trip.objects.update(finished_at=self.now - timedelta(days=1))
        self.send(self.driver, "get", f"trips/{trip}/", code=403)

    def test_another_hospital_is_refused(self):
        far = self.create_facility(user=self.create_user())
        far.refresh_from_db()
        stranger = self.member([VIEW, RUN, MANAGE], far.default_internal_organization)
        trip = self.call()
        for path in ("config/", "board/", "history/", f"trips/{trip}/", "vehicles/"):
            self.send(stranger, "get", path, code=403)
        # Things of another hospital cannot be reached through one's own.
        self.send(stranger, "get", f"trips/{trip}/", code=404, facility=far)
        for what, data in (
            ("assign", self.plan()),
            ("cancel", {"reason": "x"}),
            ("step", {"step": "reached"}),
        ):
            self.send(
                stranger, "post", f"trips/{trip}/{what}/", data, 404, facility=far
            )
        self.send(
            stranger,
            "post",
            f"vehicles/{self.van.external_id}/state/",
            {"state": "available"},
            404,
            facility=far,
        )
        self.send(
            stranger,
            "post",
            "crew/",
            {"user": str(self.driver.external_id), "may_drive": False},
            404,
            facility=far,
        )
        far_van = self.new_vehicle("FAR", facility=far)
        self.assign(trip, 404, van=far_van)

    def test_a_visit_of_another_hospital_cannot_be_linked(self):
        far = self.create_facility(user=self.create_user())
        visit = self.new_visit(facility=far)
        trip = self.call()
        self.do(trip, "link", {"encounter": str(visit.external_id)}, 404)
        self.call(404, encounter=str(visit.external_id))
        found = self.send(self.desk, "get", "visits/", {"search": "Linked"})
        self.assertEqual(found["results"], [])


class SetupTests(AmbulanceFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()

    def body(self, **extra):
        return {"registration": "kl 07  x 9", "kind": "basic", **extra}

    def test_vehicles(self):
        made = self.send(self.boss, "post", "vehicles/", self.body(odometer=50))
        self.send(self.boss, "post", "vehicles/", self.body(), 409)
        path = f"vehicles/{made['id']}/"
        self.send(self.boss, "put", path, self.body(odometer=40, equipment=["Oxygen"]))
        van = Vehicle.objects.get(external_id=made["id"])
        self.assertEqual((van.registration, van.odometer), ("KL 07 X 9", 40))
        self.assertEqual(VehicleLog.objects.get().note, "50 to 40")
        self.send(self.boss, "delete", path)
        self.assertEqual(len(self.send(self.boss, "get", "vehicles/")["results"]), 2)

    def test_a_vehicle_with_a_trip(self):
        path = f"vehicles/{self.van.external_id}/"
        self.run_trip(km=10)
        body = self.body(odometer=1005)
        self.send(self.boss, "put", path, body, 400)
        self.step(self.new_trip(), "left", 1010)
        self.send(self.boss, "put", path, {**body, "odometer": 1020}, 409)
        self.send(self.boss, "delete", path, code=409)

    def test_checking_the_equipment(self):
        path = f"vehicles/{self.van.external_id}/equipment/"
        self.send(self.helper, "post", path, {"missing": ["Oxygen"]})
        self.send(self.helper, "post", path, {"missing": ["Gold"]}, 409)
        van = self.send(self.looker, "get", "board/")["vehicles"][0]
        self.assertEqual(van["missing"], ["Oxygen"])
        self.assertIsNotNone(van["checked_at"])

    def test_crew(self):
        user = str(self.looker.external_id)
        self.send(self.boss, "post", "crew/", {"user": user, "may_drive": True}, 400)
        soon = localdate() + timedelta(days=9)
        for _ in range(2):
            self.send(
                self.boss,
                "post",
                "crew/",
                {"user": user, "may_drive": True, "licence_until": str(soon)},
            )
        staff = {s["id"]: s for s in self.send(self.boss, "get", "crew/")["staff"]}
        self.assertEqual(staff[user]["licence"], "soon")
        self.assertFalse(staff[str(self.desk.external_id)]["crew"])
        self.send(self.boss, "delete", f"crew/{user}/")
        self.assertFalse(CrewMember.objects.filter(user=self.looker).exists())
        self.new_trip()
        self.send(self.boss, "delete", f"crew/{self.driver.external_id}/", code=409)
