from datetime import timedelta
from threading import Barrier, Thread

from care.utils.tests.base import CareAPITestBase
from django.db import IntegrityError, connection, transaction
from rest_framework.test import APIClient, APITransactionTestCase

from care_theatre.models import SurgeryCase
from care_theatre.tests.base import TheatreFixtureMixin, TheatreTestBase


class RoomTests(TheatreTestBase):
    def test_room_links_to_a_location_once(self):
        location = self.new_location("Theatre C")
        data = {"location": str(location.external_id)}
        room = self.post(self.url("rooms/"), data)
        self.assertEqual(room["location"]["name"], "Theatre C")
        self.post(self.url("rooms/"), data, 409)

    def test_beds_and_inactive_locations_are_rejected(self):
        for kwargs in ({"form": "bd"}, {"status": "inactive"}):
            location = self.new_location("Unusable", **kwargs)
            self.post(self.url("rooms/"), {"location": str(location.external_id)}, 400)

    def test_room_with_bookings_cannot_be_retired_and_retired_room_not_booked(self):
        case = self.booked_case()
        url = self.url(f"rooms/{self.room.external_id}/")
        response = self.client.put(url, {"is_active": False}, format="json")
        self.assertEqual(response.status_code, 409)
        self.move(case["id"], "cancelled", reason="Synthetic")
        response = self.client.put(url, {"is_active": False}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        other = self.new_case()
        self.post(self.case_url(other["id"], "schedule/"), self.slot(), 400)


class BookingTests(TheatreTestBase):
    def other(self, **kwargs):
        return self.new_case(surgeon=str(self.other_surgeon.external_id), **kwargs)

    def test_new_case_is_requested_and_patient_comes_from_encounter(self):
        case = self.new_case()
        self.assertEqual(case["status"], "requested")
        self.assertEqual(case["patient"]["id"], str(self.encounter.patient.external_id))

    def test_room_overlap_is_refused(self):
        self.booked_case()
        case = self.other()
        late = self.start + timedelta(hours=1)
        error = self.post(
            self.case_url(case["id"], "schedule/"), self.slot(start=late), 409
        )
        self.assertIn("room", error["detail"].lower())

    def test_surgeon_overlap_is_refused_in_another_room(self):
        self.booked_case()
        case = self.new_case()
        error = self.post(
            self.case_url(case["id"], "schedule/"), self.slot(self.other_room), 409
        )
        self.assertIn("surgeon", error["detail"].lower())

    def test_adjacent_and_cancelled_slots_are_free(self):
        first = self.booked_case()
        case = self.new_case()
        self.post(
            self.case_url(case["id"], "schedule/"),
            self.slot(start=self.start + timedelta(hours=2)),
        )
        self.move(first["id"], "cancelled", reason="Synthetic")
        self.booked_case()

    def test_changing_surgeon_cannot_create_an_overlap(self):
        self.booked_case()
        case = self.other()
        self.post(self.case_url(case["id"], "schedule/"), self.slot(self.other_room))
        self.edit(case["id"], 409)

    def test_bad_times_are_refused(self):
        case = self.new_case()
        url = self.case_url(case["id"], "schedule/")
        self.post(url, self.slot(hours=-1), 400)
        self.post(url, self.slot(hours=30), 400)
        naive = {**self.slot(), "scheduled_start": "2030-01-01T09:00:00"}
        self.post(url, naive, 400)

    def test_database_itself_refuses_the_overlap(self):
        first = SurgeryCase.objects.get(external_id=self.booked_case()["id"])
        second = SurgeryCase.objects.get(external_id=self.other()["id"])
        with self.assertRaises(IntegrityError), transaction.atomic():
            SurgeryCase.objects.filter(pk=second.pk).update(
                status="scheduled",
                room=first.room,
                scheduled_start=first.scheduled_start,
                scheduled_end=first.scheduled_end,
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            SurgeryCase.objects.filter(pk=second.pk).update(status="scheduled")

    def test_day_window_returns_overlapping_cases(self):
        case = self.booked_case()
        middle = self.start + timedelta(minutes=30)
        window = {
            "window_start": middle.isoformat(),
            "window_end": (middle + timedelta(hours=8)).isoformat(),
        }
        results = self.client.get(self.url("cases/"), window).json()["results"]
        self.assertEqual([r["id"] for r in results], [case["id"]])
        window["window_start"] = (self.start + timedelta(hours=2)).isoformat()
        self.assertEqual(self.client.get(self.url("cases/"), window).json()["count"], 0)


class ConcurrentBookingTests(TheatreFixtureMixin, APITransactionTestCase):
    """Real parallel requests, each on its own database connection."""

    fake = CareAPITestBase.fake
    for _name in (
        "create_user",
        "create_facility",
        "create_patient",
        "create_encounter",
        "create_role_with_permissions",
        "attach_role_facility_organization_user",
    ):
        locals()[_name] = getattr(CareAPITestBase, _name)
    del _name

    def setUp(self):
        super().setUp()
        self.build_world()

    def race(self, requests):
        barrier = Barrier(len(requests))
        codes = []

        def run(url, data):
            try:
                client = APIClient(raise_request_exception=False)
                client.force_authenticate(user=self.surgeon)
                barrier.wait(timeout=20)
                codes.append(client.post(url, data, format="json").status_code)
            finally:
                connection.close()

        threads = [Thread(target=run, args=request) for request in requests]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=60)
        return sorted(codes)

    def booked(self):
        return SurgeryCase.objects.filter(status="scheduled").count()

    def test_same_room_different_surgeons(self):
        surgeons = [self.member(self.role) for _ in range(4)]
        cases = [self.new_case(surgeon=str(s.external_id)) for s in surgeons]
        codes = self.race(
            [(self.case_url(c["id"], "schedule/"), self.slot()) for c in cases]
        )
        self.assertEqual(codes, [200, 409, 409, 409])
        self.assertEqual(self.booked(), 1)

    def test_same_surgeon_different_rooms(self):
        rooms = [self.new_room(f"Theatre {n}") for n in range(4)]
        cases = [self.new_case() for _ in rooms]
        codes = self.race(
            [
                (self.case_url(c["id"], "schedule/"), self.slot(r))
                for c, r in zip(cases, rooms, strict=True)
            ]
        )
        self.assertEqual(codes, [200, 409, 409, 409])
        self.assertEqual(self.booked(), 1)

    def test_same_transition_twice_records_one_event(self):
        case = self.booked_case()
        self.sign(case["id"], "preoperative")
        request = (self.case_url(case["id"], "transition/"), {"status": "ready"})
        self.assertEqual(self.race([request, request]), [200, 409])
        events = SurgeryCase.objects.get(external_id=case["id"]).events
        self.assertEqual(events.filter(to_status="ready").count(), 1)

    def test_two_surgeries_using_the_last_item(self):
        cases = [
            self.booked_case(self.room),
            self.booked_case(
                self.other_room, surgeon=str(self.other_surgeon.external_id)
            ),
        ]
        for case in cases:
            self.advance(case["id"], "in_progress")
        stock = self.new_stock("Synthetic mesh", 1, price="900")
        data = {"kind": "implant", "stock": str(stock.external_id), "quantity": "1"}
        codes = self.race([(self.case_url(c["id"], "items/"), data) for c in cases])
        self.assertEqual(codes, [200, 409])
        stock.refresh_from_db()
        self.assertEqual(stock.net_content, 0)
