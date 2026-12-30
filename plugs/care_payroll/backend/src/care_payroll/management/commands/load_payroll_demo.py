"""Sample attendance and pay. Every salary, number and account is made up.

Marks past shifts already on the roster, so run load_shifts_demo first. Safe to repeat.
"""

from datetime import date, timedelta
from decimal import Decimal

from care.facility.models import Facility
from care.utils.time_util import care_now
from care_shifts.roster import members
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.timezone import localdate

from care_payroll.models import (
    Adjustment,
    Attendance,
    LeaveAllowance,
    PayLine,
    PayRun,
    Salary,
    StaffDetails,
    TaxYear,
)
from care_payroll.payroll import (
    attendance_of,
    draft,
    finalise,
    lock_payroll,
    published,
    stamp,
)
from care_payroll.statutory import tax_year

SALARIES = {
    "care-nurse": 28000,
    "care-nurse-bindu": 26000,
    "care-nurse-jincy": 27500,
    "care-nurse-reshma": 25000,
    "care-nurse-shiny": 25500,
    "care-dr-rajeev": 95000,
    "care-dr-binu": 90000,
    "care-doctor": 85000,
    "care-reception": 18000,
    "care-billing": 20000,
    "care-lab": 22000,
    "care-pharm-sneha": 21000,
}
# Name, direction, percent, value, for everyone.
LINES = (("Sample travel allowance", "add", False, 1000, True),)
# Replaced by the built-in PF and income tax.
OLD_LINES = ("Sample fund deduction", "Sample tax deduction")
DOCTORS = ("care-dr-rajeev", "care-dr-binu", "care-doctor")
ALLOWANCES = {"casual": 12, "sick": 10, "earned": 15}
WHY = "Sample data"


class Command(BaseCommand):
    help = "Add sample salaries, pay lines, leave allowances, attendance and a month."

    def add_arguments(self, parser):
        parser.add_argument("--facility", required=True, help="The hospital's id")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("This is sample data, so it needs DEBUG=True")
        facility = Facility.objects.filter(external_id=options["facility"]).first()
        if not facility:
            raise CommandError("No hospital has this id")
        lock_payroll(facility)
        today = localdate()
        this_month = today.replace(day=1)
        last_month = (this_month - timedelta(days=1)).replace(day=1)
        people = {
            user.username: user
            for user in members(facility).filter(username__in=SALARIES)
        }
        for name, user in people.items():
            if not Salary.objects.filter(facility=facility, user=user).exists():
                Salary.objects.create(
                    facility=facility,
                    user=user,
                    amount=SALARIES[name],
                    start=last_month,
                )
        for name, direction, is_percent, value, everyone in LINES:
            PayLine.objects.get_or_create(
                facility=facility,
                name=name,
                defaults={
                    "direction": direction,
                    "is_percent": is_percent,
                    "value": Decimal(value),
                    "for_everyone": everyone,
                },
            )
        PayLine.objects.filter(facility=facility, name__in=OLD_LINES).update(
            deleted=True
        )
        self.legal(facility, people, last_month)
        for kind, days in ALLOWANCES.items():
            LeaveAllowance.objects.get_or_create(
                facility=facility,
                user=None,
                kind=kind,
                year=last_month.year,
                defaults={"days": days},
            )
        marked = self.mark(facility, people, today)
        nurse = people.get("care-nurse")
        if (
            nurse
            and not Adjustment.objects.filter(facility=facility, user=nurse).exists()
            and not PayRun.objects.filter(facility=facility, month=this_month).exists()
        ):
            Adjustment.objects.create(
                facility=facility,
                user=nurse,
                month=this_month,
                direction="add",
                amount=500,
                note="Sample bonus for extra work",
            )
        slips = 0
        if (
            people
            and not PayRun.objects.filter(facility=facility, month=last_month).exists()
        ):
            run = finalise(
                facility, last_month, None, stamp(draft(facility, last_month)[0]), WHY
            )
            slips = run.slips.count()
        self.stdout.write(
            f"{len(people)} people with pay, {marked} shifts marked, "
            f"{slips} payslips made for {last_month:%B %Y}"
        )

    def legal(self, facility, people, last_month):
        """PF, ESI and taxes on, with sample numbers and the pay since April."""
        row = lock_payroll(facility)
        if row.statutory:
            return
        start = f"{last_month:%Y-%m}"
        row.statutory = {
            **dict.fromkeys(("pf", "esi", "pt", "tds"), start),
            "basic_percent": "60",
            "state": "MH",
            "pf_code": "SAMPLE000",
            "esi_code": "SAMPLE000",
            "pt_number": "SAMPLE000",
            "tan": "",
        }
        row.save()
        year = tax_year(last_month)
        until = (last_month - timedelta(days=1)).replace(day=1)
        for i, (name, user) in enumerate(people.items()):
            StaffDetails.objects.get_or_create(
                facility=facility,
                user=user,
                defaults={
                    "pan": f"AAAAA{i:04}A",
                    "uan": f"{100000000000 + i}",
                    "esi_number": f"{1000000000 + i}",
                    "bank_account": f"{100000000 + i}",
                    "ifsc": "ABCD0000001",
                },
            )
            if name in DOCTORS and until >= date(year, 4, 1):
                months = (until.year - year) * 12 + until.month - 3
                TaxYear.objects.get_or_create(
                    facility=facility,
                    user=user,
                    year=year,
                    defaults={
                        "before_until": until,
                        "before_income": SALARIES[name] * months,
                    },
                )

    def mark(self, facility, people, today):
        """Past shifts, with one each absent, half, late, and the newest left open."""
        duties = list(
            published(facility)
            .filter(
                user__in=people.values(),
                day__lt=today,
                day__gte=today - timedelta(days=40),
                end__lt=care_now() - timedelta(hours=1),
            )
            .order_by("start", "pk")
        )
        done = attendance_of(duties)
        if done:
            return 0
        now, rows = care_now(), []
        for i, duty in enumerate(duties[:-2]):
            outcome = {5: "absent", 9: "half"}.get(i % 20, "worked")
            late = outcome == "worked" and i % 11 == 3  # noqa: PLR2004
            minutes = 25 if late else -5
            here = outcome != "absent"
            rows.append(
                Attendance(
                    duty=duty,
                    outcome=outcome,
                    late=late,
                    arrived_at=duty.start + timedelta(minutes=minutes)
                    if here
                    else None,
                    left_at=duty.end + timedelta(minutes=5)
                    if outcome == "worked"
                    else None,
                    reason=WHY,
                    history={
                        "changes": [
                            {
                                "at": now.isoformat(),
                                "by": WHY,
                                "by_id": None,
                                "step": "marked",
                                "outcome": outcome,
                                "late": late,
                                "left_early": False,
                                "reason": WHY,
                            }
                        ]
                    },
                )
            )
        Attendance.objects.bulk_create(rows)
        return len(rows)
