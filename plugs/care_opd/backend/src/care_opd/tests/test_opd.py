from datetime import timedelta
from uuid import uuid4

from care.emr.models.scheduling.booking import TokenBooking, TokenSlot
from care.emr.models.scheduling.schedule import (
    Availability,
    SchedulableResource,
    Schedule,
)
from care.emr.models.scheduling.token import Token
from care.emr.resources.patient.otp_based_flow import PatientOTPWriteSpec
from care.security.permissions.token import TokenPermissions
from care.security.permissions.schedule import SchedulePermissions
from care.utils.tests.base import CareAPITestBase
from care.utils.time_util import care_now
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils.timezone import localdate, localtime

from care_opd import opd
from care_opd.models import Call, Screen
from care_opd.permissions import OpdPermissions

LIST = [TokenPermissions.can_list_token.name]
DESK = [
    *LIST,
    TokenPermissions.can_write_token.name,
    SchedulePermissions.can_write_booking.name,
    SchedulePermissions.can_list_booking.name,
]
MANAGE = [OpdPermissions.can_manage_opd_screen.name]
PHONE = "+919000000123"


class OpdFixtures:
    def setUp(self):
        self.facility = self.new_facility()
        self.desk = self.member(DESK)
        self.boss = self.member(MANAGE)
        self.asha = self.doctor("Asha", "Menon")
        self.binu = self.doctor("Binu", "Kurian")
        self.patient = self.person("Meera Nair")
        self.login(self.desk)

    def login(self, user):
        self.client.force_authenticate(user=user)

    def new_facility(self):
        facility = self.create_facility(user=self.create_user())
        facility.refresh_from_db()
        return facility

    def member(self, permissions, facility=None):
        user = self.create_user()
        self.attach_role_facility_organization_user(
            (facility or self.facility).default_internal_organization,
            user,
            self.create_role_with_permissions(permissions),
        )
        return user

    def doctor(self, first, last):
        user = self.create_user(first_name=first, last_name=last, prefix="Dr")
        self.attach_role_facility_organization_user(
            self.facility.default_internal_organization,
            user,
            self.create_role_with_permissions([]),
        )
        return SchedulableResource.objects.create(
            facility=self.facility, resource_type="practitioner", user=user
        )

    def person(self, name, phone=PHONE):
        return self.create_patient(
            name=name, phone_number=phone, gender="female", deleted=False
        )

    def timetable(self, doctor, places=1):
        now = care_now()
        schedule = Schedule.objects.create(
            resource=doctor,
            name="OPD",
            valid_from=now - timedelta(days=2),
            valid_to=now + timedelta(days=2),
        )
        return Availability.objects.create(
            schedule=schedule,
            name="OPD",
            slot_type="appointment",
            slot_size_in_minutes=1440,
            tokens_per_slot=places,
            create_tokens=False,
            reason="",
            availability=[],
        )

    def book(self, doctor=None, patient=None, days=0, by=None):
        doctor = doctor or self.asha
        day = localtime(care_now()).replace(hour=0, minute=0, second=0, microsecond=0)
        start = day + timedelta(days=days)
        slot = TokenSlot.objects.create(
            resource=doctor,
            availability=self.timetable(doctor),
            start_datetime=start,
            end_datetime=start + timedelta(hours=23, minutes=59, seconds=59),
            allocated=1,
        )
        return TokenBooking.objects.create(
            token_slot=slot,
            patient=patient or self.patient,
            status="booked",
            booked_by=by,
        )

    def url(self, path, facility=None):
        facility = facility or self.facility
        return f"/api/care_opd/facility/{facility.external_id}/{path}/"

    def post(self, path, data=None, status=200):
        response = self.client.post(self.url(path), data or {}, format="json")
        self.assertEqual(response.status_code, status, response.content)
        return response.json()

    def today(self):
        response = self.client.get(self.url("today"))
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["patients"]

    def states(self):
        return {row["name"]: row["state"] for row in self.today()}

    def token(self, name="Meera Nair"):
        return next(row["token"] for row in self.today() if row["name"] == name)

    def walk_in(self, patient=None, doctor=None, status=200):
        patient = patient or self.patient
        return self.post(
            "walk_in",
            {
                "doctor": str((doctor or self.asha).external_id),
                "phone_number": patient.phone_number,
                "partial_id": str(patient.external_id)[:5],
            },
            status,
        )

    def screen(self, **fields):
        return Screen.objects.create(facility=self.facility, name="Hall", **fields)

    def tv(self, screen):
        self.client.force_authenticate(user=None)
        response = self.client.get(f"/api/care_opd/tv/{screen.key}/data/")
        self.assertEqual(response.status_code, 200)
        self.login(self.desk)
        return response.json()


class OpdTests(OpdFixtures, CareAPITestBase):
    # The whole day, as the reception and the doctor see it

    def test_booked_online_to_done(self):
        booking = self.book()
        row = self.today()[0]
        self.assertEqual((row["state"], row["online"]), ("expected", True))
        answer = self.post(f"bookings/{booking.external_id}/arrive")
        self.assertEqual(answer["label"], "OP-1")
        self.assertEqual(self.states(), {"Meera Nair": "waiting"})
        self.post(f"tokens/{self.token()}/call")
        booking.refresh_from_db()
        self.assertEqual(booking.status, "in_consultation")
        self.post(f"tokens/{self.token()}/done")
        booking.refresh_from_db()
        self.assertEqual(booking.status, "fulfilled")
        self.assertEqual(self.states(), {"Meera Nair": "done"})

    def test_arriving_twice_gives_one_token(self):
        booking = self.book()
        self.post(f"bookings/{booking.external_id}/arrive")
        self.post(f"bookings/{booking.external_id}/arrive", status=409)
        self.assertEqual(Token.objects.filter(patient=self.patient).count(), 1)

    def test_only_todays_bookings(self):
        booking = self.book(days=1)
        self.assertEqual(self.today(), [])
        self.post(f"bookings/{booking.external_id}/arrive", status=400)

    def test_booked_patient_who_did_not_come(self):
        booking = self.book()
        self.post(f"bookings/{booking.external_id}/missed")
        self.assertEqual(self.states(), {"Meera Nair": "missed"})
        self.post(f"bookings/{booking.external_id}/missed", status=409)

    def test_late_patient_keeps_the_booking(self):
        """And so pays once, also after having a token and going away."""
        booking = self.book()
        self.post(f"bookings/{booking.external_id}/missed")
        self.post(f"bookings/{booking.external_id}/arrive")
        self.post(f"tokens/{self.token()}/left")
        self.assertEqual(self.states(), {"Meera Nair": "missed"})
        self.assertEqual(self.walk_in()["label"], "OP-2")
        self.assertEqual([row["state"] for row in self.today()], ["waiting"])
        self.assertEqual(TokenBooking.objects.filter(patient=self.patient).count(), 1)

    def test_cancelled_booking_is_not_listed(self):
        booking = self.book()
        booking.status = "cancelled"
        booking.save()
        self.assertEqual(self.today(), [])

    def test_one_patient_with_the_doctor_at_a_time(self):
        self.walk_in()
        self.walk_in(self.person("Ravi Das"))
        self.post(f"tokens/{self.token()}/call")
        path = f"tokens/{self.token('Ravi Das')}/call"
        self.assertIn("OP-1", str(self.post(path, status=409)))
        self.post(path, {"finish_current": True})
        self.assertEqual(
            self.states(), {"Meera Nair": "done", "Ravi Das": "with_doctor"}
        )

    def test_other_doctor_is_not_held_up(self):
        self.walk_in()
        self.walk_in(self.person("Ravi Das"), self.binu)
        self.post(f"tokens/{self.token()}/call")
        self.post(f"tokens/{self.token('Ravi Das')}/call")
        self.assertEqual(set(self.states().values()), {"with_doctor"})

    def test_a_mistaken_done_can_be_undone(self):
        booking = self.book()
        self.post(f"bookings/{booking.external_id}/arrive")
        self.walk_in(self.person("Ravi Das"))
        token = self.token()
        self.post(f"tokens/{token}/call")
        self.post(f"tokens/{token}/done")
        self.post(f"tokens/{token}/back")
        booking.refresh_from_db()
        self.assertEqual(booking.status, "checked_in")
        # Comes before those who have not been seen at all.
        self.assertEqual(self.today()[0]["name"], "Meera Nair")
        self.assertTrue(self.today()[0]["again"])
        self.post(f"tokens/{token}/call")

    def test_patient_who_left(self):
        self.walk_in()
        token = self.token()
        self.post(f"tokens/{token}/left")
        self.assertEqual(self.today(), [])
        self.post(f"tokens/{token}/call", status=409)

    def test_done_needs_a_call(self):
        self.walk_in()
        self.post(f"tokens/{self.token()}/done", status=409)
        self.post(f"tokens/{self.token()}/call_again", status=409)

    # Walk-in

    def test_walk_in_takes_a_place_in_the_timetable(self):
        availability = self.timetable(self.asha)
        availability.availability = [
            {"day_of_week": day, "start_time": "00:00:00", "end_time": "23:59:00"}
            for day in range(7)
        ]
        availability.slot_size_in_minutes = 1439
        availability.save()
        self.walk_in()
        self.assertEqual(
            TokenBooking.objects.get(patient=self.patient).status, "checked_in"
        )
        # The only place is taken: the next one still gets a token.
        self.walk_in(self.person("Ravi Das"))
        self.assertEqual(set(self.states().values()), {"waiting"})

    def test_walk_in_uses_todays_booking(self):
        booking = self.book()
        self.walk_in()
        booking.refresh_from_db()
        self.assertEqual(booking.status, "checked_in")
        self.assertEqual(len(self.today()), 1)

    def test_walk_in_twice(self):
        self.walk_in()
        self.assertIn("OP-1", str(self.walk_in(status=409)))
        self.walk_in(doctor=self.binu)

    def test_find_tells_little(self):
        found = self.post("walk_in/find", {"phone_number": PHONE})
        self.assertEqual(set(found[0]), {"partial_id", "name", "gender"})
        self.assertEqual(self.post("walk_in/find", {"phone_number": "+91900"}), [])

    def test_wrong_partial_id(self):
        self.post(
            "walk_in",
            {
                "doctor": str(self.asha.external_id),
                "phone_number": PHONE,
                "partial_id": "zzzzz",
            },
            404,
        )

    # Who may

    def test_strangers(self):
        self.walk_in()
        token = self.token()
        self.login(self.member(DESK, self.new_facility()))
        self.assertEqual(self.client.get(self.url("config")).status_code, 403)
        self.assertEqual(self.today(), [])
        self.post(f"tokens/{token}/call", status=403)
        self.walk_in(self.person("Ravi Das"), status=403)
        self.post("walk_in/find", {"phone_number": PHONE}, 403)

    def test_looking_only(self):
        booking = self.book()
        self.walk_in(self.person("Ravi Das"), self.binu)
        token = self.token("Ravi Das")
        self.login(self.member(LIST))
        self.assertEqual(len(self.today()), 2)
        self.post(f"tokens/{token}/call", status=403)
        self.post(f"bookings/{booking.external_id}/arrive", status=403)

    def test_other_hospitals_address(self):
        """Allowed in both, but the token is not in the hospital of the address."""
        self.walk_in()
        token, other = self.token(), self.new_facility()
        self.login(self.member(DESK, other))
        response = self.client.post(self.url(f"tokens/{token}/call", other))
        self.assertEqual(response.status_code, 404)

    def test_screens_need_the_right(self):
        body = {"name": "Hall", "doctors": [str(self.asha.external_id)]}
        self.post("screens", body, 403)
        self.assertEqual(self.client.get(self.url("screens")).status_code, 403)
        self.post(f"doctors/{self.asha.external_id}/room", {"name": "Room 1"}, 403)
        self.login(self.boss)
        made = self.post("screens", body)
        self.assertFalse(made["show_names"])
        changed = self.post(f"screens/{made['id']}/new_link")
        self.assertNotEqual(made["path"], changed["path"])
        self.assertEqual(self.client.get(made["path"]).status_code, 404)
        self.assertEqual(self.client.get(changed["path"]).status_code, 200)
        url = self.url(f"screens/{made['id']}")
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.get(changed["path"]).status_code, 404)

    # The TV

    def test_tv_follows_the_day_and_hides_names(self):
        self.login(self.boss)
        self.post(f"doctors/{self.asha.external_id}/room", {"name": "Room 7"})
        self.login(self.desk)
        screen = self.screen()
        self.assertEqual(self.tv(screen)["boards"], [])
        self.walk_in()
        self.walk_in(self.person("Ravi Das"))
        board = self.tv(screen)["boards"][0]
        self.assertEqual((board["doctor"], board["room"]), ("Dr Asha Menon", "Room 7"))
        self.assertEqual((board["now"], len(board["next"])), ([], 2))
        self.post(f"tokens/{self.token()}/call")
        seen = self.tv(screen)
        self.assertEqual(seen["boards"][0]["now"], [{"token": "OP-1"}])
        self.assertEqual([c["token"] for c in seen["calls"]], ["OP-1"])
        for private in ("Meera", "Ravi", PHONE, str(self.patient.external_id)):
            self.assertNotIn(private, str(seen))
        self.post(f"tokens/{self.token()}/call_again")
        self.assertEqual(len(self.tv(screen)["calls"]), 2)
        self.post(f"tokens/{self.token()}/done")
        seen = self.tv(screen)
        self.assertEqual((seen["boards"][0]["now"], seen["calls"]), ([], []))

    def test_tv_short_names_if_chosen(self):
        self.walk_in()
        seen = self.tv(self.screen(show_names=True))
        self.assertEqual(seen["boards"][0]["next"][0]["name"], "Meera N.")
        self.assertNotIn("Nair", str(seen))

    def test_tv_for_chosen_doctors(self):
        self.walk_in(doctor=self.binu)
        screen = self.screen()
        screen.doctors.set([self.asha])
        seen = self.tv(screen)
        self.assertEqual([b["doctor"] for b in seen["boards"]], ["Dr Asha Menon"])

    def test_unknown_tv_link(self):
        self.assertEqual(self.client.get("/api/care_opd/tv/guess/").status_code, 404)
        self.assertEqual(
            self.client.get("/api/care_opd/tv/guess/data/").status_code, 404
        )

    # CARE's own pages

    def test_calls_made_in_cares_own_queue_are_announced(self):
        self.walk_in()
        token = Token.objects.get(patient=self.patient)
        token.status = opd.IN_PROGRESS
        token.save()
        token.save()
        self.assertEqual(Call.objects.filter(token=token).count(), 1)

    def test_closing_the_visit_finishes_the_token(self):
        booking = self.book()
        self.post(f"bookings/{booking.external_id}/arrive")
        self.post(f"tokens/{self.token()}/call")
        visit = self.create_encounter(
            self.patient,
            self.facility,
            self.facility.default_internal_organization,
            status="in_progress",
        )
        TokenBooking.objects.filter(pk=booking.pk).update(associated_encounter=visit)
        visit.status = "completed"
        visit.save()
        self.assertEqual(self.states(), {"Meera Nair": "done"})
        self.post(f"tokens/{self.token()}/back", status=400)

    def test_yesterdays_token(self):
        self.walk_in()
        token = Token.objects.get(patient=self.patient)
        token.queue.date = localdate() - timedelta(days=1)
        token.queue.save()
        self.assertEqual(self.today(), [])
        self.post(f"tokens/{token.external_id}/call", status=400)

    def test_day_is_opened_under_a_lock(self):
        """Two people opening one day together must not each create its times."""
        schedule = Schedule.objects.create(
            resource=self.asha,
            name="All week",
            valid_from=care_now() - timedelta(days=1),
            valid_to=care_now() + timedelta(days=30),
        )
        Availability.objects.create(
            schedule=schedule,
            name="Morning",
            slot_type="appointment",
            slot_size_in_minutes=30,
            tokens_per_slot=1,
            create_tokens=False,
            reason="",
            availability=[
                {"day_of_week": d, "start_time": "09:00:00", "end_time": "11:00:00"}
                for d in range(7)
            ],
        )
        url = f"/api/v1/facility/{self.facility.external_id}/slots/get_slots_for_day/"
        ask = {
            "resource_type": "practitioner",
            "resource_id": str(self.asha.user.external_id),
            "day": str((care_now() + timedelta(days=2)).date()),
        }
        with CaptureQueriesContext(connection) as queries:
            first = self.client.post(url, ask, format="json")
        self.assertEqual(first.status_code, 200, first.data)
        self.assertEqual(len(first.data["results"]), 4)
        self.assertTrue(
            any("FOR NO KEY UPDATE" in q["sql"] for q in queries.captured_queries)
        )
        again = self.client.post(url, ask, format="json")
        self.assertEqual(len(again.data["results"]), 4)

    def test_patient_can_register_with_only_name_sex_and_age(self):
        spec = PatientOTPWriteSpec(name="Meera", gender="female", age=30)
        patient = spec.de_serialize()
        self.assertIsNone(patient.geo_organization)
        self.assertIsNone(patient.pincode)
        with self.assertRaises(ValueError):
            PatientOTPWriteSpec(
                name="Meera", gender="female", age=30, geo_organization=uuid4()
            )
