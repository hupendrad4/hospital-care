from concurrent.futures import ThreadPoolExecutor
from datetime import date, time, timedelta
from io import StringIO
from threading import Barrier
from uuid import uuid4

from care.emr.models import FacilityLocation
from care.utils.tests.base import CareAPITestBase
from care.utils.time_util import care_now
from care_shifts.models import Duty, Leave, ShiftType
from care_shifts.roster import times
from django.core.management import CommandError, call_command
from django.db import connections
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.utils.timezone import localdate
from rest_framework.test import APIClient, APITransactionTestCase

from care_payroll.models import Attendance, PayRun, Payslip, Salary
from care_payroll.payroll import leave_days

MARK, VIEW, MANAGE = "can_mark_attendance", "can_view_payroll", "can_manage_payroll"
DECIDE = "can_decide_leave"
LONG_AGO = date(2020, 1, 1)


def last_month():
    return (localdate().replace(day=1) - timedelta(days=1)).replace(day=1)


class PayrollFixtures:
    def build(self):
        self.facility = self.create_facility(user=self.create_user())
        self.facility.refresh_from_db()
        self.root = self.facility.default_internal_organization
        self.boss = self.member([MARK, VIEW, MANAGE, DECIDE])
        self.payer = self.member([VIEW, MANAGE])
        self.marker = self.member([MARK])
        self.nurse = self.member([])
        self.other = self.member([])
        self.ward = FacilityLocation.objects.create(
            facility=self.facility,
            name="Ward",
            description="",
            status="active",
            operational_status="U",
            system_availability_status="available",
            form="wa",
            mode="kind",
        )
        self.morning = self.shift("Morning", 7, 14)
        self.night = self.shift("Night", 21, 7)
        self.month = last_month()
        self.key = f"{self.month:%Y-%m}"
        self.size = (localdate().replace(day=1) - self.month).days

    def role(self, permissions):
        # CARE's helper picks a random name, and role names must be unique.
        return self.create_role_with_permissions(permissions, f"Role {uuid4()}")

    def member(self, permissions):
        user = self.create_user()
        self.attach_role_facility_organization_user(
            self.root, user, self.role(permissions)
        )
        return user

    def shift(self, name, start, end):
        return ShiftType.objects.create(
            facility=self.facility,
            name=name,
            start_time=time(start),
            end_time=time(end),
        )

    def duty(self, user=None, day=None, shift=None, published=True, **between):
        day, shift = day or self.month, shift or self.morning
        start, end = times(shift, day)
        return Duty.objects.create(
            facility=self.facility,
            user=user or self.nurse,
            shift=shift,
            location=self.ward,
            day=between.get("day_of", day),
            start=between.get("start", start),
            end=between.get("end", end),
            published_at=care_now() if published else None,
        )

    def running(self, start=-5, end=300, **extra):
        """A shift around now, in minutes."""
        now = care_now()
        begin = now + timedelta(minutes=start)
        return self.duty(
            start=begin,
            end=now + timedelta(minutes=end),
            day_of=extra.pop("day_of", localdate(begin)),
            **extra,
        )

    def leave_for(self, user, first, last, kind="unpaid", status="approved"):
        return Leave.objects.create(
            facility=self.facility,
            user=user,
            first=first,
            last=last,
            kind=kind,
            reason="private words",
            status=status,
        )

    def salary(self, user=None, amount=None, start=LONG_AGO):
        return Salary.objects.create(
            facility=self.facility,
            user=user or self.nurse,
            amount=self.size * 1000 if amount is None else amount,
            start=start,
        )

    def url(self, path, facility=None):
        return f"/api/care_payroll/facility/{(facility or self.facility).external_id}/{path}"

    def send(self, user, method, path, data=None, code=200, facility=None):
        self.client.force_authenticate(user)
        response = getattr(self.client, method)(
            self.url(path, facility),
            data,
            **({} if method == "get" else {"format": "json"}),
        )
        self.assertEqual(response.status_code, code, response.content)
        return response.json()

    def mark(self, duty, by=None, code=200, version=0, **data):
        return self.send(
            by or self.marker,
            "post",
            "attendance/mark/",
            {
                "duties": [{"id": str(duty.external_id), "version": version}],
                "outcome": "worked",
                "reason": "Ward register",
                **data,
            },
            code,
        )

    def seen(self, by=None):
        return self.send(by or self.payer, "get", f"months/{self.key}/")

    def finalise(self, by=None, code=200, **data):
        body = {"stamp": self.seen().get("stamp", ""), **data}
        return self.send(
            by or self.payer, "post", f"months/{self.key}/finalise/", body, code
        )

    def slip(self, user=None):
        name = str((user or self.nurse).external_id)
        return next(s for s in self.seen()["slips"] if s["user"]["id"] == name)


class AttendanceTests(PayrollFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()

    def press(self, duty, what, by=None, code=200):
        return self.send(
            by or self.nurse, "post", f"attendance/{duty.external_id}/{what}/", {}, code
        )

    def test_arriving_and_leaving(self):
        duty = self.running(end=5)
        self.assertEqual(self.press(duty, "arrive"), {"late": False})
        self.press(duty, "arrive", code=409)
        self.assertEqual(self.press(duty, "leave"), {"left_early": False})
        self.press(duty, "leave", code=409)
        row = Attendance.objects.get()
        self.assertEqual(
            [c["step"] for c in row.history["changes"]], ["arrived", "left"]
        )

    def test_late_and_leaving_early_are_both_kept(self):
        duty = self.running(start=-30)
        self.assertEqual(self.press(duty, "arrive"), {"late": True})
        self.assertEqual(self.press(duty, "leave"), {"left_early": True})

    def test_when_the_buttons_work(self):
        early = self.running(start=90, end=200)
        self.press(early, "arrive", code=400)
        self.press(early, "leave", code=400)
        self.send(
            self.marker,
            "post",
            "attendance/rules/",
            {"early_minutes": 120, "grace_minutes": 10},
        )
        self.press(early, "arrive")
        over = self.running(start=-300, end=-10)
        self.press(over, "arrive", code=400)

    def test_only_my_own_published_shift(self):
        duty = self.running()
        self.press(duty, "arrive", by=self.other, code=404)
        hidden = self.running(user=self.other, published=False)
        self.press(hidden, "arrive", by=self.other, code=404)

    def test_a_night_shift_can_be_left_after_midnight(self):
        duty = self.running(start=-480, end=30, day_of=localdate() - timedelta(days=1))
        Attendance.objects.create(duty=duty, arrived_at=duty.start)
        mine = self.send(self.nurse, "get", "mine/")
        self.assertEqual([d["can_leave"] for d in mine["now"]], [True])
        board = self.send(self.marker, "get", "attendance/")
        self.assertEqual([d["id"] for d in board["duties"]], [str(duty.external_id)])
        self.press(duty, "leave")

    def test_a_manager_corrects_with_a_reason_and_the_old_answer_is_kept(self):
        duty = self.running()
        self.press(duty, "arrive")
        self.mark(duty, version=1, reason=" ", code=400)
        self.mark(duty, version=0, outcome="half", code=409)
        self.mark(duty, version=1, outcome="half", reason="Went home ill")
        row = self.send(self.marker, "get", "attendance/")["duties"][0]
        self.assertEqual((row["state"], row["reason"]), ("half", "Went home ill"))
        self.assertEqual([c["outcome"] for c in row["changes"]], ["worked", "half"])
        self.assertTrue(row["changes"][1]["by"])
        self.assertIsNotNone(row["arrived_at"])

    def test_nobody_marks_their_own(self):
        duty = self.running(user=self.marker)
        self.mark(duty, code=403)
        self.mark(duty, by=self.create_super_user(), outcome="absent")

    def test_marking_needs_permission_and_a_started_shift(self):
        duty = self.running()
        self.mark(duty, by=self.payer, code=403)
        self.mark(duty, by=self.nurse, code=403)
        self.send(self.payer, "get", "attendance/", code=403)
        later = self.running(start=300, end=600, user=self.other)
        self.mark(later, code=400)

    def test_a_past_shift_is_not_marked_until_someone_says(self):
        duty = self.duty()
        rows = self.send(
            self.marker, "get", "attendance/unmarked/", {"month": self.key}
        )
        self.assertEqual((rows["total"], rows["duties"][0]["state"]), (1, "not_marked"))
        self.mark(duty, outcome="absent")
        rows = self.send(
            self.marker, "get", "attendance/unmarked/", {"month": self.key}
        )
        self.assertEqual(rows["total"], 0)

    def test_the_day_shows_who_is_missing_and_who_is_away(self):
        self.running(start=-30)
        self.running(start=-2, user=self.other)
        self.leave_for(self.payer, localdate(), localdate(), kind="sick")
        self.client.force_authenticate(self.marker)
        response = self.client.get(self.url("attendance/"))
        states = {d["user"]["id"]: d["state"] for d in response.json()["duties"]}
        self.assertEqual(states[str(self.nurse.external_id)], "missing")
        self.assertEqual(states[str(self.other.external_id)], "due")
        self.assertEqual(len(response.json()["on_leave"]), 1)
        self.assertNotContains(response, "sick")
        self.assertNotContains(response, "private words")

    def test_a_shift_taken_off_the_roster_no_longer_counts(self):
        self.salary()
        duty = self.duty()
        self.mark(duty, outcome="absent")
        self.assertEqual(self.slip()["cut"], "1000.00")
        Duty.objects.filter(pk=duty.pk).update(deleted=True)
        self.assertEqual(self.slip()["cut"], "0.00")
        self.mark(duty, version=1, code=409)


class LeaveBalanceTests(PayrollFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()

    def allow(self, days, user=None, year=2026, by=None, code=200, kind="casual"):
        return self.send(
            by or self.boss,
            "post",
            "balances/",
            {
                "user": user and str(user.external_id),
                "kind": kind,
                "year": year,
                "days": days,
            },
            code,
        )

    def balance(self, year, user=None, kind="casual"):
        people = self.send(self.boss, "get", "balances/", {"year": year})["people"]
        wanted = str((user or self.nurse).external_id)
        person = next(p for p in people if p["user"]["id"] == wanted)
        row = next(r for r in person["leave"] if r["kind"] == kind)
        return row["days"], row["used"], row["left"]

    def test_leave_over_new_year_is_split(self):
        leave = self.leave_for(
            self.nurse, date(2026, 12, 30), date(2027, 1, 3), kind="casual"
        )
        self.assertEqual(
            [leave_days([leave], y)[self.nurse.pk, "casual"] for y in (2026, 2027)],
            [2, 3],
        )
        self.allow(12)
        self.assertEqual(self.balance(2026), (12, 2, 10))
        self.assertEqual(self.balance(2027), (12, 3, 9))

    def test_only_approved_leave_is_used(self):
        self.allow(1)
        day = date(2026, 5, 1)
        self.leave_for(self.nurse, day, day, "casual", "requested")
        self.leave_for(self.nurse, day, day, "casual", "cancelled")
        self.assertEqual(self.balance(2026), (1, 0, 1))
        self.leave_for(self.nurse, day, day + timedelta(days=1), "casual")
        self.assertEqual(self.balance(2026), (1, 2, -1))

    def test_a_persons_own_days_and_a_later_year(self):
        self.assertEqual(self.balance(2026), (None, 0, None))
        self.allow(12)
        self.allow(15, year=2027)
        self.allow(20, user=self.nurse)
        self.assertEqual(self.balance(2026)[0], 20)
        self.assertEqual(self.balance(2026, self.other)[0], 12)
        self.assertEqual(self.balance(2027, self.other)[0], 15)
        self.allow(None, user=self.nurse)
        self.assertEqual(self.balance(2026)[0], 12)
        self.allow(9)
        self.assertEqual(self.balance(2026)[0], 9)

    def test_who_may_see_and_change(self):
        for user in (self.payer, self.marker, self.nurse):
            self.send(user, "get", "balances/", code=403)
            self.allow(5, by=user, code=403)
        self.allow(5, user=self.boss, code=403)
        mine = self.send(self.nurse, "get", "mine/")
        self.assertEqual(len(mine["leave"]), 6)


class PayrollTests(PayrollFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()

    def give_salary(self, amount, start, user=None, by=None, code=200):
        return self.send(
            by or self.payer,
            "post",
            "salaries/",
            {
                "user": str((user or self.nurse).external_id),
                "amount": str(amount),
                "start": str(start),
            },
            code,
        )

    def add_line(self, name="Fund", code=200, **data):
        return self.send(
            self.payer,
            "post",
            "lines/",
            {"name": name, "direction": "deduct", "value": "100", **data},
            code,
        )

    def adjust(self, code=200, by=None, user=None, **data):
        return self.send(
            by or self.payer,
            "post",
            "adjustments/",
            {
                "user": str((user or self.nurse).external_id),
                "month": self.key,
                "direction": "add",
                "amount": "250",
                "note": "Extra night",
                **data,
            },
            code,
        )

    def paid(self, *slips, code=200, **data):
        return self.send(
            self.payer,
            "post",
            f"months/{self.key}/paid/",
            {
                "slips": [s["id"] for s in slips],
                "on": str(localdate()),
                "method": "bank",
                **data,
            },
            code,
        )

    def test_a_night_over_the_month_end_belongs_to_its_first_day(self):
        self.salary()
        before = self.month - timedelta(days=1)
        last = localdate().replace(day=1) - timedelta(days=1)
        self.mark(self.duty(day=before, shift=self.night), outcome="absent")
        self.assertEqual(self.slip()["days"]["absent"], 0)
        night = self.duty(day=last, shift=self.night)
        # After the last night of last month is over, whatever today is.
        Duty.objects.filter(pk=night.pk).update(end=care_now() - timedelta(minutes=1))
        self.mark(night, outcome="absent")
        self.assertEqual(
            (self.slip()["days"]["absent"], self.slip()["cut"]), (1, "1000.00")
        )

    def test_a_running_last_night_holds_the_month_open(self):
        self.salary()
        last = localdate().replace(day=1) - timedelta(days=1)
        self.running(day_of=last)
        self.assertIn("still running", self.seen()["not_yet"])
        self.finalise(note="ok", code=409)

    def test_this_month_cannot_be_final_yet(self):
        self.salary()
        self.key = f"{localdate():%Y-%m}"
        self.finalise(code=409)

    def test_unpaid_leave_over_two_months(self):
        self.salary()
        self.leave_for(
            self.nurse,
            self.month - timedelta(days=2),
            self.month + timedelta(days=2),
        )
        self.leave_for(
            self.nurse,
            self.month + timedelta(days=10),
            self.month + timedelta(days=10),
            kind="sick",
        )
        days = self.slip()["days"]
        self.assertEqual((days["unpaid_leave"], days["paid_leave"]), (3, 1))
        self.assertEqual(self.slip()["cut"], "3000.00")

    def test_pay_never_shows_the_kind_or_reason_of_leave(self):
        self.salary()
        self.leave_for(self.nurse, self.month, self.month, kind="maternity")
        self.client.force_authenticate(self.payer)
        for path in (f"months/{self.key}/", "people/"):
            response = self.client.get(self.url(path))
            self.assertNotContains(response, "maternity")
            self.assertNotContains(response, "private words")

    def test_joining_and_a_raise_through_the_screens(self):
        self.give_salary(self.size * 1000, self.month + timedelta(days=5))
        self.assertEqual(self.slip()["days"]["employed"], self.size - 5)
        self.give_salary(self.size * 2000, self.month + timedelta(days=10))
        self.assertEqual(self.slip()["net"], f"{5 * 1000 + (self.size - 10) * 2000}.00")
        people = self.send(self.payer, "get", "people/")["people"]
        row = next(p for p in people if p["id"] == str(self.nurse.external_id))
        self.assertEqual(len(row["salaries"]), 2)
        # The same date again replaces it, and the old row stays in the table.
        self.give_salary(self.size * 3000, self.month + timedelta(days=10))
        self.assertEqual(Salary.objects.count(), 2)
        self.assertEqual(Salary._base_manager.count(), 3)  # noqa: SLF001

    def test_someone_who_left_the_hospital_is_still_paid(self):
        self.salary()
        self.nurse.is_active = False
        self.nurse.save()
        self.assertEqual(len(self.seen()["slips"]), 1)

    def test_someone_with_shifts_and_no_salary_is_named(self):
        self.duty()
        self.assertEqual(len(self.seen()["without_salary"]), 1)

    def test_a_shift_before_the_salary_starts_is_named_too(self):
        self.salary(start=self.month + timedelta(days=9))
        self.duty(day=self.month + timedelta(days=12))
        self.assertEqual(self.seen()["without_salary"], [])
        self.duty(day=self.month + timedelta(days=4))
        seen = self.seen()
        self.assertEqual((len(seen["slips"]), len(seen["without_salary"])), (1, 1))

    def test_lines_for_everyone_and_for_one_person(self):
        self.salary()
        self.salary(self.other)
        fund = self.add_line(for_everyone=True)
        tax = self.add_line("Tax", is_percent=True, value="10")
        self.assertEqual(self.slip()["deducted"], "100.00")
        path = f"people/{self.nurse.external_id}/line/"
        self.send(self.payer, "post", path, {"line": tax["id"], "applies": True})
        self.send(
            self.payer,
            "post",
            path,
            {"line": fund["id"], "applies": True, "value": "40"},
        )
        self.assertEqual(self.slip()["deducted"], f"{40 + self.size * 100}.00")
        self.assertEqual(self.slip(self.other)["deducted"], "100.00")
        self.send(self.payer, "post", path, {"line": fund["id"], "applies": False})
        self.send(self.payer, "post", path, {"line": tax["id"], "applies": None})
        self.assertEqual(self.slip()["deducted"], "0.00")
        self.add_line("fund2", is_percent=True, value="101", code=400)
        self.add_line(code=409)
        self.send(
            self.payer,
            "post",
            path,
            {"line": tax["id"], "applies": True, "value": "500"},
            code=400,
        )

    def test_a_line_changed_to_percent_drops_peoples_own_amounts(self):
        self.salary()
        line = self.add_line()
        path = f"people/{self.nurse.external_id}/line/"
        body = {"line": line["id"], "applies": True, "value": "500"}
        self.send(self.payer, "post", path, body)
        self.send(
            self.payer,
            "put",
            f"lines/{line['id']}/",
            {"name": "Fund", "direction": "deduct", "is_percent": True, "value": "1"},
        )
        self.assertEqual(self.slip()["deducted"], f"{self.size * 10}.00")

    def test_a_final_month_does_not_change(self):
        self.salary()
        line = self.add_line(for_everyone=True)
        extra = self.adjust()
        duty = self.duty()
        self.mark(duty)
        self.finalise()
        before = self.slip()
        self.give_salary(1, LONG_AGO)
        self.mark(duty, version=1, outcome="absent")
        self.send(self.payer, "delete", f"lines/{line['id']}/")
        self.leave_for(self.nurse, self.month, self.month + timedelta(days=5))
        self.assertEqual(self.slip(), before)
        self.adjust(code=409)
        self.send(self.payer, "delete", f"adjustments/{extra['id']}/", code=409)
        self.finalise(code=409)

    def test_the_month_must_be_the_one_that_was_seen(self):
        self.salary()
        seen = self.seen()["stamp"]
        self.adjust()
        self.finalise(stamp=seen, code=409)
        self.assertFalse(PayRun.objects.exists())

    def test_shifts_not_marked_must_be_agreed_to(self):
        self.salary()
        self.duty()
        self.finalise(code=409)
        self.finalise(note="Ward sister confirmed by phone")
        final = self.seen()["final"]
        self.assertEqual(final["unmarked"], 1)
        self.assertEqual(final["note"], "Ward sister confirmed by phone")
        self.assertEqual(self.slip()["cut"], "0.00")

    def test_nobody_agrees_to_their_own_shifts_not_marked(self):
        self.salary(self.payer)
        self.duty(self.payer)
        self.finalise(note="Trust me", code=403)
        self.finalise(by=self.boss, note="I saw them")

    def test_pay_below_zero_stops_the_month(self):
        self.salary(amount=10)
        self.adjust(direction="deduct", amount="11")
        self.finalise(code=409)

    def test_reopening_needs_a_reason_and_nobody_marked_as_paid(self):
        self.salary()
        self.finalise()
        slip = self.slip()
        path = f"months/{self.key}/reopen/"
        self.send(self.payer, "post", path, {"reason": " "}, code=400)
        self.paid(slip)
        self.paid(slip, code=409)
        self.send(self.payer, "post", path, {"reason": "Wrong"}, code=409)
        self.send(
            self.payer,
            "post",
            f"months/{self.key}/unpaid/",
            {"slip": slip["id"], "reason": "Bank refused"},
        )
        undone = Payslip.objects.get().history["payments"][0]
        self.assertEqual((undone["method"], undone["reason"]), ("bank", "Bank refused"))
        self.send(self.payer, "post", path, {"reason": "Wrong salary"})
        self.assertEqual(self.send(self.nurse, "get", "payslips/")["slips"], [])
        self.adjust()
        self.finalise()
        self.assertEqual(self.seen()["earlier"][0]["reason"], "Wrong salary")
        self.assertEqual(Payslip.objects.count(), 2)
        self.assertEqual(len(self.send(self.nurse, "get", "payslips/")["slips"]), 1)

    def test_a_payment_date_cannot_be_in_the_future(self):
        self.salary()
        self.finalise()
        tomorrow = str(localdate() + timedelta(days=1))
        self.paid(self.slip(), on=tomorrow, code=400)

    def test_everyone_sees_only_their_own_final_payslips(self):
        self.salary()
        self.salary(self.other)
        self.assertEqual(self.send(self.nurse, "get", "payslips/")["slips"], [])
        self.finalise()
        mine = self.send(self.nurse, "get", "payslips/")["slips"]
        self.assertEqual([s["user"]["id"] for s in mine], [str(self.nurse.external_id)])
        theirs = self.slip(self.other)["id"]
        self.send(self.nurse, "get", f"payslips/{mine[0]['id']}/")
        self.send(self.nurse, "get", f"payslips/{theirs}/", code=404)
        self.send(self.marker, "get", f"payslips/{theirs}/", code=404)
        self.send(self.payer, "get", f"payslips/{theirs}/")

    def test_only_pay_staff_reach_pay(self):
        viewer = self.member([VIEW])
        for user in (self.nurse, self.marker):
            for path in ("people/", f"months/{self.key}/"):
                self.send(user, "get", path, code=403)
        self.send(viewer, "get", "people/")
        for user in (self.nurse, self.marker, viewer):
            self.give_salary(5, LONG_AGO, by=user, code=403)
            self.adjust(by=user, code=403)
            self.finalise(by=user, code=403)
            for path in ("reopen", "paid", "unpaid"):
                self.send(user, "post", f"months/{self.key}/{path}/", {}, code=403)
            self.send(user, "post", "lines/", {}, code=403)
            self.send(
                user, "post", f"people/{self.other.external_id}/line/", {}, code=403
            )

    def test_nobody_changes_their_own_pay(self):
        own = self.salary(self.payer)
        line = self.add_line()
        self.give_salary(99, LONG_AGO, user=self.payer, code=403)
        self.send(self.payer, "delete", f"salaries/{own.external_id}/", code=403)
        self.adjust(user=self.payer, code=403)
        self.send(
            self.payer,
            "post",
            f"people/{self.payer.external_id}/line/",
            {"line": line["id"], "applies": False},
            code=403,
        )
        # Nor through a colleague's entry.
        extra = self.adjust(by=self.boss, user=self.payer, direction="deduct")
        self.send(self.payer, "delete", f"adjustments/{extra['id']}/", code=403)

    def test_another_hospital_is_refused(self):
        self.salary()
        self.finalise()
        duty = self.running()
        theirs = self.create_facility(user=self.create_user())
        theirs.refresh_from_db()
        stranger = self.create_user()
        self.attach_role_facility_organization_user(
            theirs.default_internal_organization,
            stranger,
            self.role([MARK, VIEW, MANAGE, DECIDE]),
        )
        for path in (
            "config/",
            "mine/",
            "payslips/",
            "attendance/",
            "attendance/unmarked/",
            "balances/",
            "people/",
            f"months/{self.key}/",
        ):
            self.send(stranger, "get", path, code=403)
        slip, salary = self.slip()["id"], Salary.objects.get().external_id
        # Nor with our ids under their own hospital's address.
        self.send(stranger, "get", f"payslips/{slip}/", code=404, facility=theirs)
        self.send(stranger, "delete", f"salaries/{salary}/", code=404, facility=theirs)
        body = {
            "user": str(self.nurse.external_id),
            "amount": "1",
            "start": "2026-01-01",
        }
        self.send(stranger, "post", "salaries/", body, code=404, facility=theirs)
        body = {
            "duties": [{"id": str(duty.external_id), "version": 0}],
            "outcome": "absent",
            "reason": "x",
        }
        self.send(stranger, "post", "attendance/mark/", body, code=409, facility=theirs)
        self.assertFalse(Attendance.objects.exists())
        seen = self.send(stranger, "get", f"months/{self.key}/", facility=theirs)
        self.assertEqual(seen["slips"], [])

    def test_config(self):
        config = self.send(self.nurse, "get", "config/")
        self.assertEqual(
            [key for key, may in config["permissions"].items() if may], ["own"]
        )
        self.assertEqual(config["early_minutes"], 60)

    def test_more_people_do_not_mean_more_queries(self):
        def queries(path):
            self.client.force_authenticate(self.payer)
            with CaptureQueriesContext(connections["default"]) as context:
                self.assertEqual(self.client.get(self.url(path)).status_code, 200)
            return len(context)

        paths = (f"months/{self.key}/", "people/")
        counts = []
        for users in ((self.nurse,), (self.other, self.marker, self.boss)):
            for user in users:
                self.salary(user)
                self.mark(self.duty(user), by=self.create_super_user())
            counts.append([queries(path) for path in paths])
        self.assertEqual(counts[0], counts[1])


class DemoTests(PayrollFixtures, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build()

    def load(self):
        out = StringIO()
        call_command(
            "load_payroll_demo", facility=str(self.facility.external_id), stdout=out
        )
        return out.getvalue().strip()

    def test_it_needs_debug(self):
        with self.assertRaises(CommandError):
            self.load()

    @override_settings(DEBUG=True)
    def test_it_can_be_repeated(self):
        type(self.nurse).objects.filter(pk=self.nurse.pk).update(username="care-nurse")
        for back in range(3, 18):
            self.duty(day=localdate() - timedelta(days=back))
        first = self.load()
        self.assertRegex(first, r"^1 people with pay, 13 shifts marked, 1 payslips")
        self.assertRegex(self.load(), r"^1 people with pay, 0 shifts marked, 0 pay")
        self.assertEqual(
            (Salary.objects.count(), Payslip.objects.count(), Duty.objects.count()),
            (1, 1, 15),
        )


class RaceTests(PayrollFixtures, APITransactionTestCase):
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
            user, path, body = call
            client = APIClient()
            client.force_authenticate(user=user)
            try:
                barrier.wait()
                return client.post(self.url(path), body, format="json").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(len(calls)) as pool:
            return sorted(pool.map(run, calls))

    def test_two_people_finalising_together(self):
        self.salary()
        body = {"stamp": self.seen()["stamp"]}
        path = f"months/{self.key}/finalise/"
        codes = self.race([(user, path, body) for user in (self.payer, self.boss) * 2])
        self.assertEqual(codes, [200, 409, 409, 409])
        self.assertEqual((PayRun.objects.count(), Payslip.objects.count()), (1, 1))

    def test_an_extra_amount_while_finalising(self):
        self.salary()
        extra = {
            "user": str(self.nurse.external_id),
            "month": self.key,
            "direction": "add",
            "amount": "5",
            "note": "Late",
        }
        for _ in range(4):
            seen = {"stamp": self.seen()["stamp"]}
            codes = self.race(
                [
                    (self.payer, f"months/{self.key}/finalise/", seen),
                    (self.boss, "adjustments/", extra),
                ]
            )
            # Whichever came first, the other is told. Never both.
            self.assertEqual(codes, [200, 409])
            PayRun.objects.update(reopened_at=care_now())

    def test_two_managers_marking_one_shift(self):
        duty = self.running()
        body = {
            "duties": [{"id": str(duty.external_id), "version": 0}],
            "outcome": "absent",
            "reason": "Not here",
        }
        codes = self.race(
            [
                (self.marker, "attendance/mark/", body),
                (self.boss, "attendance/mark/", body),
                (self.nurse, f"attendance/{duty.external_id}/arrive/", {}),
            ]
        )
        self.assertEqual(codes, [200, 409, 409])
        self.assertEqual(Attendance.objects.count(), 1)

    def test_pressing_arrived_twice(self):
        duty = self.running()
        path = f"attendance/{duty.external_id}/arrive/"
        self.assertEqual(self.race([(self.nurse, path, {})] * 3), [200, 409, 409])
