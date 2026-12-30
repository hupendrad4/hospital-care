from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta
from threading import Barrier
from unittest.mock import patch

from care.emr.models import FacilityLocation
from care.emr.models.scheduling.booking import TokenBooking, TokenSlot
from care.emr.models.scheduling.schedule import SchedulableResource
from care.utils.tests.base import CareAPITestBase
from django.db import IntegrityError, connections, transaction
from django.utils.timezone import localdate, make_aware
from rest_framework.test import APIClient, APITransactionTestCase

from care_shifts.models import Duty, Leave, ShiftType, StaffingNeed

VIEW, MANAGE, DECIDE = "can_view_roster", "can_manage_roster", "can_decide_leave"


def monday():
    today = localdate()
    return today - timedelta(days=today.weekday()) + timedelta(days=14)


class ShiftFixtures:
    def build(self):
        self.facility = self.create_facility(user=self.create_user())
        self.facility.refresh_from_db()
        self.root = self.facility.default_internal_organization
        self.boss = self.member([VIEW, MANAGE, DECIDE])
        self.nurse = self.member([VIEW])
        self.other = self.member([VIEW])
        self.plain = self.member([])
        self.ward = self.new_ward("Ward")
        self.morning = self.shift("Morning", 7, 14)
        self.night = self.shift("Night", 21, 7)
        self.day = monday()

    def member(self, permissions, root=None):
        user = self.create_user()
        self.attach_role_facility_organization_user(
            root or self.root, user, self.create_role_with_permissions(permissions)
        )
        return user

    def new_ward(self, name, facility=None, form="wa"):
        return FacilityLocation.objects.create(
            facility=facility or self.facility,
            name=name,
            description="",
            status="active",
            operational_status="U",
            system_availability_status="available",
            form=form,
            mode="kind",
        )

    def shift(self, name, start, end):
        return ShiftType.objects.create(
            facility=self.facility,
            name=name,
            start_time=time(start),
            end_time=time(end),
        )

    def url(self, path):
        return f"/api/care_shifts/facility/{self.facility.external_id}/{path}"

    def send(self, user, method, path, data=None, code=200):
        self.client.force_authenticate(user)
        response = getattr(self.client, method)(
            self.url(path), data, **({} if method == "get" else {"format": "json"})
        )
        self.assertEqual(response.status_code, code, response.content)
        return response.json()

    def duty_body(self, user=None, shift=None, days=(0,), **extra):
        return {
            "user": str((user or self.nurse).external_id),
            "shift": str((shift or self.morning).external_id),
            "location": str(self.ward.external_id),
            "days": [str(self.day + timedelta(days=d)) for d in days],
            **extra,
        }

    def give(self, *args, code=200, **kwargs):
        return self.send(
            self.boss, "post", "duties/", self.duty_body(*args, **kwargs), code
        )

    def ask(self, by=None, first=0, last=1, code=200, **extra):
        return self.send(
            by or self.nurse,
            "post",
            "leave/",
            {
                "first": str(self.day + timedelta(days=first)),
                "last": str(self.day + timedelta(days=last)),
                "kind": "sick",
                "reason": "private words",
                **extra,
            },
            code,
        )

    def decide(self, leave, by=None, code=200, **data):
        return self.send(
            by or self.boss,
            "post",
            f"leave/{leave['id']}/decide/",
            {"approve": True, **data},
            code,
        )

    def week(self, user, code=200):
        return self.send(user, "get", "week/", {"start": str(self.day)}, code)

    def publish(self):
        return self.send(self.boss, "post", "week/publish/", {"start": str(self.day)})


class RosterTests(ShiftFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()

    def test_a_clash_is_skipped_and_the_other_days_are_kept(self):
        self.give(days=(1,))
        result = self.give(days=(0, 1, 2))
        self.assertEqual(result["added"], 2)
        self.assertEqual([s["why"] for s in result["skipped"]], ["busy"])
        self.assertEqual(Duty.objects.count(), 3)

    def test_the_database_itself_refuses_an_overlap(self):
        self.give()
        duty = Duty.objects.get()
        duty.pk, duty.external_id = None, self.boss.external_id
        with self.assertRaises(IntegrityError), transaction.atomic():
            duty.save()

    def test_night_ends_the_next_day_even_across_new_year(self):
        self.day = date(localdate().year, 12, 31)
        self.give(shift=self.night)
        duty = Duty.objects.get()
        self.assertEqual(duty.end, make_aware(datetime(self.day.year + 1, 1, 1, 7)))
        self.assertEqual(duty.end - duty.start, timedelta(hours=10))

    def test_morning_right_after_a_night_is_a_warning_only(self):
        self.give(shift=self.night)
        result = self.give(days=(1,))
        self.assertEqual((result["added"], len(result["short_rest"])), (1, 1))
        self.assertEqual(self.give(days=(3,))["short_rest"], [])

    def test_last_nights_shift_is_on_duty_at_three_in_the_morning(self):
        self.give(shift=self.night)
        self.publish()
        StaffingNeed.objects.create(location=self.ward, shift=self.night, minimum=2)
        for hours, there in ((20, 0), (22, 1), (27, 1), (31, 0)):
            moment = make_aware(datetime.combine(self.day, time())) + timedelta(
                hours=hours
            )
            with patch("care_shifts.views.care_now", return_value=moment):
                rooms = self.send(self.nurse, "get", "today/")["places"]
            now = [duty for room in rooms for duty in room["now"]]
            self.assertEqual(len(now), there, hours)
            if there:
                self.assertEqual(
                    rooms[0]["needs"],
                    [{"name": "Night", "minimum": 2, "planned": 1}],
                )

    def test_drafts_are_only_seen_by_planners(self):
        self.give()
        self.assertEqual(self.week(self.nurse)["duties"], [])
        self.assertNotIn("needs", self.week(self.nurse))
        self.assertEqual(len(self.week(self.boss)["duties"]), 1)
        self.assertEqual(self.send(self.nurse, "get", "mine/")["duties"], [])
        self.assertEqual(self.publish()["published"], 1)
        self.assertEqual(self.publish()["published"], 0)
        self.assertEqual(len(self.week(self.nurse)["duties"]), 1)
        self.assertEqual(len(self.send(self.nurse, "get", "mine/")["duties"]), 1)
        self.assertEqual(self.send(self.other, "get", "mine/")["duties"], [])

    def test_copying_a_week_twice_adds_nothing_the_second_time(self):
        self.give(days=(0, 1, 6))
        self.give(self.other, self.night, days=(6,))
        following = {"start": str(self.day + timedelta(days=9))}
        self.assertEqual(
            self.send(self.boss, "post", "week/copy/", following)["added"], 4
        )
        again = self.send(self.boss, "post", "week/copy/", following)
        self.assertEqual((again["added"], again["skipped"]), (0, []))
        self.assertEqual(
            set(
                Duty.objects.filter(day__gte=self.day + timedelta(days=7)).values_list(
                    "published_at", flat=True
                )
            ),
            {None},
        )

    def test_copying_leaves_out_people_on_leave_and_people_who_left(self):
        self.give(days=(0, 1))
        self.give(self.other, days=(0,))
        self.other.is_active = False
        self.other.save()
        self.decide(self.ask(first=7, last=7))
        result = self.send(
            self.boss, "post", "week/copy/", {"start": str(self.day + timedelta(7))}
        )
        self.assertEqual(result["added"], 1)
        self.assertEqual([s["why"] for s in result["skipped"]], ["leave"])

    def test_new_shift_times_do_not_change_old_duties(self):
        self.give()
        before = Duty.objects.get()
        body = {"name": "Morning", "start_time": "08:00", "end_time": "15:00"}
        self.send(self.boss, "put", f"types/{self.morning.external_id}/", body)
        after = Duty.objects.get()
        self.assertEqual((before.start, before.end), (after.start, after.end))
        self.give(days=(1,))
        self.assertEqual(
            Duty.objects.order_by("day").last().start,
            make_aware(datetime.combine(self.day + timedelta(1), time(8))),
        )

    def test_a_removed_shift_type_keeps_its_duties(self):
        self.give()
        self.send(self.boss, "delete", f"types/{self.morning.external_id}/")
        week = self.week(self.boss)
        self.assertEqual(week["duties"][0]["name"], "Morning")
        self.assertEqual([t["name"] for t in week["types"]], ["Night"])
        self.give(days=(1,), code=404)
        self.assertEqual(
            ShiftType.objects.create(
                facility=self.facility,
                name="Morning",
                start_time=time(7),
                end_time=time(14),
            ).name,
            "Morning",
        )

    def test_two_shift_types_cannot_share_a_name(self):
        body = {"name": " Morning ", "start_time": "08:00", "end_time": "15:00"}
        self.send(self.boss, "post", "types/", body, 409)

    def test_a_removed_duty_frees_the_person(self):
        self.give()
        duty = self.week(self.boss)["duties"][0]
        self.send(self.nurse, "delete", f"duties/{duty['id']}/", code=403)
        self.send(self.boss, "delete", f"duties/{duty['id']}/")
        self.assertEqual(self.give()["added"], 1)

    def test_only_this_hospitals_people_and_places(self):
        facility = self.create_facility(user=self.create_user())
        facility.refresh_from_db()
        stranger = self.member([VIEW, MANAGE], facility.default_internal_organization)
        self.give(stranger, code=404)
        ward = self.new_ward("Elsewhere", facility)
        self.give(location=str(ward.external_id), code=404)
        bed = self.new_ward("Bed", form="bd")
        self.give(location=str(bed.external_id), code=404)
        self.send(stranger, "get", "week/", code=403)
        self.send(stranger, "get", "mine/", code=403)
        self.send(stranger, "get", "config/", code=403)
        self.send(stranger, "post", "duties/", self.duty_body(), 403)

    def test_system_accounts_are_not_staff_and_nobody_is_listed_twice(self):
        robot = self.member([VIEW])
        robot.is_service_account = True
        robot.save()
        second = self.create_facility_organization(facility=self.facility)
        self.attach_role_facility_organization_user(
            second, self.nurse, self.create_role_with_permissions([MANAGE])
        )
        names = [s["username"] for s in self.week(self.boss)["staff"]]
        self.assertEqual(names.count(self.nurse.username), 1)
        self.assertNotIn(robot.username, names)
        self.give(robot, code=404)

    def test_needs_can_be_set_and_removed(self):
        body = {
            "location": str(self.ward.external_id),
            "shift": str(self.morning.external_id),
        }
        for minimum in (2, 3, 0, 1):
            self.send(self.boss, "post", "needs/", {**body, "minimum": minimum})
            self.assertEqual(
                [n["minimum"] for n in self.week(self.boss)["needs"]],
                [minimum] if minimum else [],
            )

    def test_viewers_cannot_change_anything(self):
        for method, path, body in (
            ("post", "duties/", self.duty_body()),
            ("post", "week/copy/", {}),
            ("post", "week/publish/", {}),
            ("post", "types/", {}),
            ("put", f"types/{self.morning.external_id}/", {}),
            ("delete", f"types/{self.morning.external_id}/", None),
            ("post", "needs/", {}),
            ("get", "leave/", None),
        ):
            self.send(self.nurse, method, path, body, 403)

    def test_someone_without_the_roster_still_has_their_own_page(self):
        self.send(self.plain, "get", "week/", code=403)
        self.send(self.plain, "get", "today/", code=403)
        self.assertEqual(
            self.send(self.plain, "get", "config/")["permissions"],
            {"view": False, "manage": False, "decide": False, "own": True},
        )
        self.ask(self.plain)
        self.assertEqual(len(self.send(self.plain, "get", "mine/")["leave"]), 1)

    def test_far_away_days_are_refused(self):
        self.give(days=(500,), code=400)
        self.ask(first=500, last=501, code=400)
        self.ask(first=2, last=1, code=400)


class LeaveTests(ShiftFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()

    def test_approved_leave_blocks_shifts_and_waiting_leave_does_not(self):
        leave = self.ask()
        self.assertEqual(self.give()["added"], 1)
        self.decide(leave, code=409)
        self.decide(leave, remove_duties=1)
        self.assertEqual(Duty.objects.count(), 0)
        result = self.give(days=(0, 1, 2))
        self.assertEqual(result["added"], 1)
        self.assertEqual({s["why"] for s in result["skipped"]}, {"leave"})

    def test_a_refused_approval_changes_nothing(self):
        leave = self.ask()
        self.give(days=(0, 1))
        self.decide(leave, remove_duties=1, code=409)
        self.assertEqual(Duty.objects.count(), 2)
        self.assertEqual(Leave.objects.get().status, "requested")

    def test_nobody_decides_their_own(self):
        leave = self.ask(self.boss)
        self.decide(leave, code=403)
        self.assertEqual(Leave.objects.get().status, "requested")
        self.decide(leave, self.member([DECIDE]))

    def test_refusing_needs_a_reason_and_is_final(self):
        leave = self.ask()
        self.decide(leave, approve=False, code=400)
        self.decide(leave, approve=False, note="Too few people")
        self.decide(leave, code=409)
        mine = self.send(self.nurse, "get", "mine/")["leave"][0]
        self.assertEqual(
            (mine["status"], mine["decision_note"]), ("refused", "Too few people")
        )

    def test_colleagues_see_only_that_someone_is_away(self):
        leave = self.ask()
        self.assertEqual(self.week(self.other)["leave"], [])
        self.assertEqual(self.week(self.boss)["leave"][0]["status"], "requested")
        self.decide(leave)
        self.client.force_authenticate(self.other)
        response = self.client.get(self.url("week/"), {"start": str(self.day)})
        self.assertEqual(len(response.json()["leave"]), 1)
        self.assertNotIn(b"private words", response.content)
        self.assertNotIn(b"sick", response.content)
        self.assertEqual(self.send(self.other, "get", "mine/")["leave"], [])

    def test_a_planner_who_does_not_decide_leave_gets_no_reasons(self):
        self.ask()
        planner = self.member([VIEW, MANAGE])
        self.send(planner, "get", "leave/", code=403)
        self.assertNotIn("reason", self.week(planner)["leave"][0])

    def test_overlapping_requests_are_refused_until_cancelled(self):
        leave = self.ask(first=0, last=3)
        self.ask(first=3, last=5, code=409)
        self.send(self.other, "post", f"leave/{leave['id']}/cancel/", {}, 403)
        self.send(self.nurse, "post", f"leave/{leave['id']}/cancel/", {})
        self.send(self.nurse, "post", f"leave/{leave['id']}/cancel/", {}, 409)
        self.ask(first=3, last=5)

    def test_cancelling_approved_leave_frees_the_days(self):
        leave = self.ask()
        self.decide(leave)
        self.send(self.nurse, "post", f"leave/{leave['id']}/cancel/", {})
        self.assertEqual(self.give()["added"], 1)

    def test_a_decider_can_enter_leave_for_someone_else(self):
        self.ask(self.boss, user=str(self.nurse.external_id))
        self.assertEqual(Leave.objects.get().user, self.nurse)
        self.ask(self.nurse, user=str(self.other.external_id), code=403)

    def test_the_decider_sees_shifts_and_appointments_on_those_days(self):
        self.ask()
        self.give(days=(1, 2))
        resource = SchedulableResource.objects.create(
            facility=self.facility, user=self.nurse
        )
        start = make_aware(datetime.combine(self.day, time(10)))
        slot = TokenSlot.objects.create(
            resource=resource,
            start_datetime=start,
            end_datetime=start + timedelta(hours=1),
        )
        for status in ("booked", "cancelled"):
            TokenBooking.objects.create(
                token_slot=slot, patient=self.create_patient(), status=status
            )
        row = self.send(self.boss, "get", "leave/")["waiting"][0]
        self.assertEqual((len(row["duties"]), row["appointments"]), (1, 1))
        self.assertEqual(row["reason"], "private words")


class RaceTests(ShiftFixtures, APITransactionTestCase):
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
            client.force_authenticate(user=self.boss)
            try:
                barrier.wait()
                response = client.post(self.url(call[0]), call[1], format="json")
                return response.status_code, response.json()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(len(calls)) as pool:
            return list(pool.map(run, calls))

    def test_two_managers_giving_one_person_a_shift(self):
        results = self.race([("duties/", self.duty_body(days=(0, 1)))] * 4)
        self.assertEqual([code for code, _ in results], [200] * 4)
        self.assertEqual(sorted(r["added"] for _, r in results), [0, 0, 0, 2])
        self.assertEqual(Duty.objects.count(), 2)

    def test_copying_a_week_at_the_same_moment(self):
        self.give(days=(0, 1))
        self.give(self.other, days=(0, 1))
        body = {"start": str(self.day + timedelta(days=7))}
        self.race([("week/copy/", body)] * 4)
        self.assertEqual(Duty.objects.count(), 8)

    def test_a_shift_and_leave_approved_at_the_same_moment(self):
        for week in range(3):
            leave = self.ask(first=week * 7, last=week * 7)
            self.race(
                [
                    ("duties/", self.duty_body(days=(week * 7,))),
                    (f"leave/{leave['id']}/decide/", {"approve": True}),
                ]
            )
            approved = Leave.objects.get(external_id=leave["id"]).status == "approved"
            working = Duty.objects.filter(
                day=self.day + timedelta(days=week * 7)
            ).exists()
            self.assertNotEqual(approved, working)
