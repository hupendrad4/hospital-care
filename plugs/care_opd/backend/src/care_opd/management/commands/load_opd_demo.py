from datetime import timedelta

from care.emr.models import Patient
from care.emr.models.scheduling.schedule import (
    Availability,
    SchedulableResource,
    Schedule,
)
from care.facility.models import Facility
from care.users.models import User
from care.utils.time_util import care_now
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from care_opd import opd
from care_opd.models import Screen


class Command(BaseCommand):
    help = "Waiting-room screen, room names and today's tokens for a demo hospital"

    def add_arguments(self, parser):
        parser.add_argument("--facility", required=True)

    @transaction.atomic
    def handle(self, *args, **options):
        facility = Facility.objects.filter(external_id=options["facility"]).first()
        if not facility:
            raise CommandError("Hospital not found")
        user = User.objects.filter(is_superuser=True).first()
        Screen.objects.get_or_create(facility=facility, name="Main waiting hall")
        doctors = list(
            SchedulableResource.objects.filter(
                facility=facility, resource_type=opd.PRACTITIONER, user__deleted=False
            ).order_by("user__first_name")[:4]
        )
        self.timetable(doctors[0])
        patients = list(Patient.objects.order_by("pk")[:16])
        for number, doctor in enumerate(doctors, 1):
            room = opd.room_of(doctor, create=True)
            if room.name == "OPD":
                room.name = f"Room {number}"
                room.save(update_fields=["name"])
            if any(token for _, token, _, _ in opd.todays([doctor])):
                continue
            mine = patients[(number - 1) * 4 : number * 4]
            tokens = [opd.give_token(doctor, patient, None, user) for patient in mine]
            for token in tokens[:1]:
                opd.call(token, doctor, user)
        self.stdout.write("OPD demo ready")

    def timetable(self, doctor):
        """One doctor with places at any hour, so booking can be tried at any time."""
        name = "Demo OPD, all day"
        if Schedule.objects.filter(resource=doctor, name=name).exists():
            return
        schedule = Schedule.objects.create(
            resource=doctor,
            name=name,
            valid_from=care_now() - timedelta(days=1),
            valid_to=care_now() + timedelta(days=365),
            is_public=True,
        )
        # Not until midnight: CARE gives a place that ends then a wrong date.
        for start, end in (("00:00", "08:00"), ("08:00", "16:00"), ("16:00", "23:45")):
            Availability.objects.create(
                schedule=schedule,
                name=f"{name}, from {start}",
                slot_type="appointment",
                slot_size_in_minutes=20,
                tokens_per_slot=4,
                create_tokens=False,
                reason="",
                availability=[
                    {
                        "day_of_week": day,
                        "start_time": f"{start}:00",
                        "end_time": f"{end}:00",
                    }
                    for day in range(7)
                ],
            )
