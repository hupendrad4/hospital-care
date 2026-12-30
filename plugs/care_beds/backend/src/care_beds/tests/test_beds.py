from datetime import timedelta

from care.emr.models import FacilityLocation
from care.utils.tests.base import CareAPITestBase
from care.utils.time_util import care_now
from django.test import override_settings

from care_beds.models import BedBooking, BedCategory, LocationCategory
from care_beds.tests.base import LOOK, BedFixtures


class BedTestBase(BedFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()


class BoardTests(BedTestBase):
    def test_shows_category_price_and_state(self):
        board = self.board()
        self.assertEqual(board["categories"][0]["price"], "1500")
        self.assertEqual([b["state"] for b in board["beds"]], ["free", "free"])
        self.assertEqual(self.state()["category"], str(self.category.external_id))

    def test_a_bed_can_differ_from_its_ward(self):
        deluxe = self.new_category("Deluxe", self.price("Deluxe bed", 6500))
        LocationCategory.objects.create(location=self.bed, category=deluxe)
        self.assertEqual(self.state()["category"], str(deluxe.external_id))
        self.assertEqual(
            self.state(self.other_bed)["category"], str(self.category.external_id)
        )

    def test_name_is_hidden_from_those_who_cannot_open_the_visit(self):
        self.assign()
        self.assertEqual(self.state()["occupant"]["patient"]["name"], "Test Patient")
        self.book(self.other_bed)
        self.client.force_authenticate(user=self.looker)
        bed = self.state()
        self.assertEqual(bed["state"], "occupied")
        self.assertNotIn("patient", bed["occupant"])
        self.assertNotIn("Phone Booking", str(self.board()))

    def test_needs_permission(self):
        self.client.force_authenticate(user=self.create_user())
        self.board(403)
        self.client.force_authenticate(user=self.looker)
        self.book(code=403)
        self.post(f"beds/{self.bed.external_id}/status/", {"status": "cleaning"}, 403)
        self.assertEqual(self.client.get(self.url("categories/")).status_code, 403)
        self.client.force_authenticate(user=self.reception)
        self.book()

    def test_another_hospitals_bed_is_not_reachable(self):
        mine = self.bed
        self.facility = self.create_facility(user=self.owner)
        self.facility.refresh_from_db()
        foreign = self.location("X")
        self.facility = mine.facility
        self.book(foreign, 404)


class BookingTests(BedTestBase):
    def test_booked_bed_is_not_free_for_those_dates_only(self):
        self.book(start=self.now + timedelta(days=5))
        self.assertEqual(self.state()["state"], "free")
        self.assertEqual(len(self.state()["bookings"]), 1)
        params = {
            "start": (self.now + timedelta(days=6)).isoformat(),
            "end": (self.now + timedelta(days=8)).isoformat(),
        }
        self.assertEqual(self.state(**params)["state"], "reserved")

    def test_refuses_overlap_but_allows_back_to_back(self):
        self.book()
        self.book(code=409, start=self.now + timedelta(days=1))
        self.book(start=self.now + timedelta(days=2))

    def test_refuses_an_occupied_or_out_of_use_bed(self):
        self.assign()
        self.book(code=409)
        self.post(
            f"beds/{self.other_bed.external_id}/status/",
            {"status": "out_of_use", "reason": "Broken rail"},
        )
        self.assertEqual(self.state(self.other_bed)["reason"], "Broken rail")
        self.book(self.other_bed, 409)

    def test_past_dates_and_missing_name_are_refused(self):
        self.book(code=400, start=self.now - timedelta(days=5))
        self.book(code=400, patient_name="")
        self.book(code=400, phone_number="12")

    def test_ended_booking_stops_holding_the_bed(self):
        self.book()
        BedBooking.objects.update(
            start=self.now - timedelta(days=2), end=self.now - timedelta(minutes=1)
        )
        self.assertEqual(self.state()["state"], "free")
        self.assign()

    def test_cancel(self):
        booking = self.book()
        self.post(f"bookings/{booking['id']}/cancel/", {}, 400)
        self.post(f"bookings/{booking['id']}/cancel/", {"reason": "Changed plans"})
        self.post(f"bookings/{booking['id']}/cancel/", {"reason": "Again"}, 409)
        self.assertEqual(self.state()["state"], "free")


class AssignTests(BedTestBase):
    def test_only_one_patient_a_bed(self):
        self.assign()
        self.assertEqual(self.state()["state"], "occupied")
        self.assign(encounter=self.new_encounter("Other"), code=409)

    def test_booked_bed_goes_only_to_the_person_who_booked(self):
        booking = self.book()
        self.assign(code=409)
        self.assertEqual(self.core_assign().status_code, 409)
        self.assign(booking=booking["id"])
        self.assertEqual(BedBooking.objects.get().status, "admitted")

    def test_the_same_phone_number_is_the_person_who_booked(self):
        self.book()
        visitor = self.new_encounter("Phone Booking", "+919000000200")
        self.assertEqual(self.core_assign(encounter=visitor).status_code, 200)
        self.assertEqual(BedBooking.objects.get().encounter, visitor)

    def test_arriving_a_few_hours_early_uses_the_booking(self):
        self.book(start=self.now + timedelta(hours=5))
        visitor = self.new_encounter("Phone Booking", "+919000000200")
        self.assign(encounter=visitor)
        self.assertEqual(BedBooking.objects.get().encounter, visitor)

    def test_the_board_offers_a_patient_their_own_booked_bed(self):
        self.book()
        visitor = self.new_encounter("Phone Booking", "+919000000200")
        self.client.force_authenticate(user=self.looker)
        mine = self.state(patient=str(visitor.patient.external_id))
        self.assertEqual((mine["state"], mine["booked_for_patient"]), ("free", True))
        other = self.state(patient=str(self.encounter.patient.external_id))
        self.assertEqual(other["state"], "reserved")

    def test_the_board_tells_the_sex_of_the_patient_being_placed(self):
        patient = self.encounter.patient
        patient.gender = "male"
        patient.save()
        board = self.board(patient=str(patient.external_id))
        self.assertEqual(board["patient_gender"], "male")
        self.assertIsNone(self.board()["patient_gender"])

    def test_cares_own_screens_follow_the_same_rules(self):
        for code in "HKCI":
            FacilityLocation.objects.filter(pk=self.bed.pk).update(
                operational_status=code
            )
            self.assertEqual(self.core_assign().status_code, 409, code)
        FacilityLocation.objects.filter(pk=self.bed.pk).update(operational_status="U")
        self.assertEqual(self.core_assign().status_code, 200)

    def test_hospitals_without_categories_are_left_alone(self):
        BedCategory.objects.update(deleted=True)
        FacilityLocation.objects.filter(pk=self.bed.pk).update(operational_status="C")
        self.assertEqual(self.core_assign().status_code, 200)

    def test_move_sends_the_old_bed_for_cleaning(self):
        self.assign()
        self.assign(self.other_bed)
        self.assertEqual(self.state()["state"], "cleaning")
        self.assertEqual(self.state(self.other_bed)["state"], "occupied")
        self.assign(code=409)
        self.post(f"beds/{self.bed.external_id}/status/", {"status": "free"})
        self.assertEqual(self.state()["state"], "free")

    def test_a_patient_who_left_cannot_be_given_a_bed(self):
        self.encounter.status = "completed"
        self.encounter.save()
        self.assign(code=403)


class FrontDeskTests(BedTestBase):
    """May place someone they just admitted, but not move or discharge anyone."""

    def setUp(self):
        super().setUp()
        self.desk = self.member(
            [
                *LOOK,
                "can_book_bed",
                "can_give_bed",
                "can_create_encounter",
                "can_list_encounter",
                "can_read_encounter",
            ]
        )
        self.client.force_authenticate(self.desk)

    def names(self):
        rows = self.client.get(self.url("patients/")).json()["results"]
        return [row["patient"]["name"] for row in rows]

    def test_gives_a_first_bed_but_cannot_move(self):
        self.assertEqual(self.names(), ["Test Patient"])
        self.assign()
        self.assertEqual(self.state()["state"], "occupied")
        self.assign(self.other_bed, code=403)
        self.assertEqual(self.names(), [])
        self.assertEqual(self.core_assign(self.other_bed).status_code, 403)

    def test_cannot_end_a_stay(self):
        response = self.core_assign()
        self.assertEqual(response.status_code, 200, response.content)
        url = (
            f"/api/v1/facility/{self.facility.external_id}"
            f"/location/{self.bed.external_id}/association/{response.json()['id']}/"
        )
        data = {
            "status": "completed",
            "start_datetime": self.now.isoformat(),
            "end_datetime": care_now().isoformat(),
        }
        self.assertEqual(self.client.put(url, data, format="json").status_code, 403)
        self.assertEqual(self.client.delete(url).status_code, 403)
        self.client.force_authenticate(self.nurse)
        self.assertEqual(self.client.put(url, data, format="json").status_code, 200)

    def test_without_the_permission_no_bed_can_be_given(self):
        self.client.force_authenticate(
            self.member([*LOOK, "can_list_encounter", "can_read_encounter"])
        )
        self.assertEqual(self.core_assign().status_code, 403)
        self.assign(code=403)


class DischargeTests(BedTestBase):
    @override_settings(BED_STATUS_AFTER_DISCHARGE="H")
    def test_discharge_releases_the_bed_for_cleaning(self):
        self.assign()
        self.leave("discharged")
        self.assertEqual(self.state()["state"], "cleaning")
        self.leave("completed")
        self.assertEqual(self.state()["state"], "cleaning")
        self.post(f"beds/{self.bed.external_id}/status/", {"status": "free"})
        self.assign(encounter=self.new_encounter("Next"))

    @override_settings(BED_STATUS_AFTER_DISCHARGE="U")
    def test_discharge_can_free_the_bed_at_once(self):
        self.assign()
        self.leave("discharged")
        self.assertEqual(self.state()["state"], "free")

    def test_a_bed_with_a_patient_cannot_be_marked_free(self):
        self.assign()
        self.post(f"beds/{self.bed.external_id}/status/", {"status": "free"}, 409)


class CategoryTests(BedTestBase):
    def test_set_up(self):
        data = {
            "name": "Deluxe",
            "amenities": ["AC", " TV "],
            "charge_definition": str(self.definition.external_id),
        }
        made = self.post("categories/", data)
        self.assertEqual(made["amenities"], ["AC", "TV"])
        self.post("categories/", data, 409)
        self.post(
            "categories/place/",
            {"location": str(self.bed.external_id), "category": made["id"]},
        )
        self.assertEqual(self.state()["category"], made["id"])
        self.post(
            "categories/place/",
            {"location": str(self.bed.external_id), "category": None},
        )
        self.assertEqual(self.state()["category"], str(self.category.external_id))
