from datetime import datetime, time, timedelta
from uuid import uuid5

from care.emr.models import Encounter, FacilityLocation
from care.emr.resources.encounter.constants import StatusChoices
from care.facility.models import Facility
from care.fixtures.context import fixture_time
from care.security.authorization.base import AuthorizationController
from care.users.models import User
from care.utils.shortcuts import get_object_or_404
from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command
from django.db import transaction
from django.utils import timezone
from rest_framework.test import APIClient

from care_theatre.checklists import STAGES
from care_theatre.models import SurgeryCase, TheatreRoom

DEFAULT_FACILITY = "OHC General Hospital"
FIXTURE_LOCATION = "Operation Theatre"

# key, operation, side, priority, days from today, hour, final status
CASES = (
    ("done", "Hernia repair", "left", "elective", -1, 9, "completed"),
    ("ready", "Gallbladder removal", "not_applicable", "elective", 0, 9, "ready"),
    ("booked", "Knee arthroscopy", "right", "elective", 0, 11, "scheduled"),
    ("urgent", "Appendix removal", "not_applicable", "emergency", 0, 13, "scheduled"),
    ("waiting", "Cataract surgery", "left", "urgent", None, None, "requested"),
    ("cancelled", "Carpal tunnel release", "right", "elective", 0, 15, "cancelled"),
)
COURSE = (
    ("preoperative", "ready"),
    ("before_anaesthesia", "anaesthesia"),
    ("before_incision", "in_progress"),
    ("before_leaving", "completed"),
)
FICTIONAL = "Fictional demo entry. Not a real patient record."


class Command(BaseCommand):
    help = "Adds fictional operating theatre data to CARE's development fixtures"

    def add_arguments(self, parser):
        parser.add_argument(
            "--facility",
            help=f"Facility id. Defaults to the fixture '{DEFAULT_FACILITY}'",
        )

    def handle(self, *args, facility=None, **options):
        if not settings.DEBUG or settings.IS_PRODUCTION:
            raise CommandError("Demo data is only for development (DEBUG must be on)")
        # The theatre permissions must exist before anyone can hold them.
        call_command("sync_permissions_roles")

        self.facility = (
            get_object_or_404(Facility, external_id=facility)
            if facility
            else Facility.objects.filter(name=DEFAULT_FACILITY).order_by("id").first()
        )
        if not self.facility:
            raise CommandError("Run load_fixtures first, or pass --facility")
        surgeons = self.surgeons()
        encounters = list(
            Encounter.objects.filter(
                facility=self.facility, status=StatusChoices.in_progress.value
            ).order_by("id")[: len(CASES)]
        )
        if not surgeons or not encounters:
            raise CommandError("This facility needs a doctor and an open encounter")

        admin = User.objects.filter(is_superuser=True, is_active=True).first()
        self.booker = self.client_for(admin or surgeons[0])
        with transaction.atomic():
            rooms = self.rooms()
            added = sum(
                self.add_case(
                    case,
                    rooms[index % len(rooms)],
                    surgeons[index % len(surgeons)],
                    encounters[index % len(encounters)],
                )
                for index, case in enumerate(CASES)
            )
        self.stdout.write(
            self.style.SUCCESS(f"Theatre demo at {self.facility.name}: {added} added")
        )

    def key(self, name):
        return uuid5(self.facility.external_id, f"theatre-demo-{name}")

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def surgeons(self):
        members = User.objects.filter(
            facilityorganizationuser__organization__facility=self.facility,
            is_superuser=False,
            is_active=True,
        ).distinct()
        able = [
            user
            for user in members
            if AuthorizationController.call(
                "can_write_theatre_note_in_facility", user, self.facility
            )
        ]
        # CARE's documented doctor login comes first, so its schedule is not empty.
        return sorted(able, key=lambda u: (u.username != "care-doctor", u.username))[:3]

    def rooms(self):
        existing = FacilityLocation.objects.filter(
            facility=self.facility, name=FIXTURE_LOCATION, status="active"
        ).first()
        locations = [existing or self.location("Demo Theatre 1")]
        locations.append(self.location("Demo Theatre 2"))
        return [
            TheatreRoom.objects.get_or_create(
                location=location, defaults={"facility": self.facility}
            )[0]
            for location in locations
        ]

    def location(self, name):
        return FacilityLocation.objects.get_or_create(
            external_id=self.key(name),
            defaults={
                "facility": self.facility,
                "name": name,
                "description": "Fictional demo theatre",
                "status": "active",
                "operational_status": "U",
                "system_availability_status": "available",
                "mode": "kind",
                "form": "ro",
            },
        )[0]

    def post(self, client, path, data):
        url = f"/api/care_theatre/facility/{self.facility.external_id}/{path}"
        # testserver is not in ALLOWED_HOSTS outside the test runner.
        response = client.post(url, data, format="json", HTTP_HOST="localhost")
        if response.status_code != 200:
            msg = f"{path}: {response.content.decode()[:500]}"
            raise CommandError(msg)
        return response.json()

    def add_case(self, spec, room, surgeon, encounter):
        key, operation, side, priority, day, hour, target = spec
        external_id = self.key(key)
        if SurgeryCase.objects.filter(external_id=external_id).exists():
            return 0
        case = self.post(
            self.booker,
            "cases/",
            {
                "encounter": str(encounter.external_id),
                "procedure_name": f"[DEMO] {operation}",
                "laterality": side,
                "priority": priority,
                "indication": FICTIONAL,
                "surgeon": str(surgeon.external_id),
            },
        )
        # A fixed id is what lets a second run recognise this case.
        SurgeryCase.objects.filter(external_id=case["id"]).update(
            external_id=external_id
        )
        if target == "requested":
            return 1

        start = timezone.make_aware(
            datetime.combine(timezone.localdate() + timedelta(days=day), time(hour))
        )
        path = f"cases/{external_id}/"
        self.post(
            self.booker,
            f"{path}schedule/",
            {
                "room": str(room.external_id),
                "scheduled_start": start.isoformat(),
                "scheduled_end": (start + timedelta(minutes=90)).isoformat(),
            },
        )
        client = self.client_for(surgeon)
        if target == "cancelled":
            self.post(
                client,
                f"{path}transition/",
                {"status": target, "reason": "Fictional: patient postponed"},
            )
        elif target != "scheduled":
            self.run_course(client, path, start, target)
        return 1

    def run_course(self, client, path, start, target):
        # Yesterday's case is replayed at yesterday's times; today's uses the
        # current time so nothing is stamped in the future.
        past = start < timezone.now() - timedelta(hours=12)
        for step, (stage, status) in enumerate(COURSE):
            at = start + timedelta(minutes=20 * step) if past else timezone.now()
            with fixture_time(at):
                self.post(
                    client,
                    f"{path}checklists/",
                    {
                        "stage": stage,
                        "responses": [
                            {"key": item["key"], "response": "confirmed"}
                            for item in STAGES[stage]["items"]
                        ],
                    },
                )
                self.post(client, f"{path}transition/", {"status": status})
                if status == "in_progress":
                    self.add_records(client, path)
            if status == target:
                return

    def add_records(self, client, path):
        self.post(
            client,
            f"{path}items/",
            {
                "kind": "implant",
                "name": "[DEMO] Mesh",
                "lot_number": "DEMO-LOT-001",
                "quantity": "1",
            },
        )
        for kind, content in (
            (
                "operation",
                {
                    "procedure_performed": FICTIONAL,
                    "findings": FICTIONAL,
                    "technique": FICTIONAL,
                    "complications": "None (fictional)",
                    "postoperative_plan": FICTIONAL,
                },
            ),
            (
                "anaesthesia",
                {
                    "technique": "general",
                    "medicines_given": FICTIONAL,
                    "events": "None (fictional)",
                    "handover": FICTIONAL,
                },
            ),
        ):
            note = self.post(
                client, f"{path}notes/", {"kind": kind, "content": content}
            )
            self.post(
                client,
                f"{path}notes/{note['id']}/sign/",
                {"revision": note["revision"]},
            )
