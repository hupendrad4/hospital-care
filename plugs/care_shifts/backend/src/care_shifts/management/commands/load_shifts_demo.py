"""A sample duty roster for last week and this week. Safe to repeat."""

from datetime import time, timedelta

from care.facility.models import Facility
from care.utils.time_util import care_now
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.timezone import localdate

from care_shifts.models import Duty, Leave, ShiftType, StaffingNeed
from care_shifts.roster import members, place, places

TYPES = (
    ("Morning", time(7), time(14), "amber"),
    ("Evening", time(14), time(21), "blue"),
    ("Night", time(21), time(7), "violet"),
    ("Office", time(9), time(17), "slate"),
)
# Who, which shift, where, and the weekdays (0 is Monday).
PLAN = (
    ("care-nurse", "Morning", "Male Medical Ward", (0, 1, 2, 3, 4)),
    ("care-nurse-bindu", "Evening", "Male Medical Ward", (0, 1, 2, 3, 4, 5)),
    ("care-nurse-jincy", "Night", "Emergency Department", (0, 1, 2, 3, 4)),
    ("care-nurse-reshma", "Morning", "Paediatric Ward", (0, 1, 2, 3, 4, 5)),
    ("care-nurse-shiny", "Evening", "Maternity Ward", (0, 1, 2, 3, 4, 5)),
    ("care-dr-rajeev", "Night", "Emergency Department", (0, 2, 4)),
    ("care-dr-binu", "Morning", "Male Medical Ward", (0, 1, 2, 3, 4)),
    ("care-doctor", "Evening", "Male Medical Ward", (0, 1, 2, 3)),
    ("care-reception", "Office", None, (0, 1, 2, 3, 4, 5)),
    ("care-billing", "Office", None, (0, 1, 2, 3, 4)),
    ("care-lab", "Morning", "Bio-Chemistry Lab", (0, 1, 2, 3, 4, 5)),
    ("care-pharm-sneha", "Evening", "Pharmacy", (0, 1, 2, 3, 4, 5)),
)
NEEDS = (
    ("Male Medical Ward", "Morning", 2),
    ("Male Medical Ward", "Evening", 3),
    ("Male Medical Ward", "Night", 1),
    ("Emergency Department", "Night", 2),
)


class Command(BaseCommand):
    help = "Add sample shifts, a roster, ward minimums and one leave request."

    def add_arguments(self, parser):
        parser.add_argument("--facility", required=True, help="The hospital's id")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("This is sample data, so it needs DEBUG=True")
        facility = Facility.objects.filter(external_id=options["facility"]).first()
        if not facility:
            raise CommandError("No hospital has this id")
        types = {}
        for name, start, end, color in TYPES:
            types[name], _ = ShiftType.objects.get_or_create(
                facility=facility,
                name=name,
                defaults={"start_time": start, "end_time": end, "color": color},
            )
        wards = {place.name: place for place in places(facility)}
        people = {user.username: user for user in members(facility)}
        for ward, shift, minimum in NEEDS:
            if ward in wards:
                StaffingNeed.objects.get_or_create(
                    location=wards[ward],
                    shift=types[shift],
                    defaults={"minimum": minimum},
                )
        today = localdate()
        monday = today - timedelta(days=today.weekday())
        wanted = [
            (people[who], types[shift], wards.get(ward), start + timedelta(days=day))
            for start in (monday - timedelta(days=7), monday)
            for who, shift, ward, days in PLAN
            if who in people
            for day in days
        ]
        added, skipped, _ = place(facility, wanted, None)
        Duty.objects.filter(pk__in=[duty.pk for duty in added]).update(
            published_at=care_now()
        )
        nurse = people.get("care-nurse-bindu")
        if nurse and not Leave.objects.filter(facility=facility, user=nurse).exists():
            Leave.objects.create(
                facility=facility,
                user=nurse,
                first=monday + timedelta(days=4),
                last=monday + timedelta(days=5),
                kind="casual",
                reason="Family function (fictional)",
            )
        self.stdout.write(f"{len(added)} shifts added, {len(skipped)} already there")
