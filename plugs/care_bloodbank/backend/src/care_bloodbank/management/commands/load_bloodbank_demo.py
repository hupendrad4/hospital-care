from datetime import timedelta

from care.emr.models import ChargeItemDefinition, Encounter
from care.emr.resources.encounter.constants import StatusChoices
from care.facility.models import Facility
from care.fixtures.context import fixture_time
from care.utils.shortcuts import get_object_or_404
from care.utils.time_util import care_now
from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command
from django.db import transaction

from care_bloodbank.bank import Bank, doctors, members, needed_tests
from care_bloodbank.checks import registered_group
from care_bloodbank.constants import COMPONENTS, GROUPS, LONGEST_LIFE
from care_bloodbank.models import Donation, Donor, Price
from care_bloodbank.specs import (
    EmergencySpec,
    IssueSpec,
    ReactionSpec,
    ReceiveSpec,
    RequestSpec,
)

FICTIONAL = "Fictional demo entry"
# Made-up amounts, only to show that a charge is added.
SAMPLE_PRICES = {"red_cells": 1450, "plasma": 400, "platelets": 400}
# How many bags of each group, in the order of GROUPS.
STOCK = {
    "red_cells": (2, 4, 1, 3, 0, 3, 0, 1),
    "plasma": (0, 2, 0, 2, 0, 2, 0, 2),
    "platelets": (0, 1, 0, 1, 0, 1, 0, 0),
    "whole_blood": (0, 1, 0, 0, 0, 0, 0, 0),
}
LOW = {"red_cells": {"O-": 2, "A-": 1, "B-": 2, "AB-": 1}, "platelets": {"O+": 2}}
VOLUME = {"whole_blood": 350, "red_cells": 280, "plasma": 200, "platelets": 60}
STAFF = ("care-lab", "care-nurse", "care-nurse-bindu", "care-nurse-jincy")


class Command(BaseCommand):
    help = "Adds a fictional blood bank to a development hospital"

    def add_arguments(self, parser):
        parser.add_argument("--facility", required=True, help="Facility id")

    def handle(self, *args, facility, **options):
        if not settings.DEBUG or settings.IS_PRODUCTION:
            msg = "Demo data is only for development (DEBUG must be on)"
            raise CommandError(msg)
        call_command("sync_permissions_roles")
        self.facility = get_object_or_404(Facility, external_id=facility)
        with transaction.atomic():
            done = self.load()
        self.stdout.write(self.style.SUCCESS(f"{self.facility.name}: {done}"))

    def load(self):
        """The same steps as on the screens, so the rules hold here too."""
        if Donation.objects.filter(
            facility=self.facility, number__startswith="DEMO-"
        ).exists():
            return "the blood bank demo is already there, nothing added"
        found = doctors(self.facility).filter(is_superuser=False)
        self.doctor = (
            found.filter(username="care-doctor").first() or found.order_by("pk").first()
        )
        people = sorted(
            members(self.facility).filter(is_superuser=False),
            key=lambda user: (user.username not in STAFF, user.username),
        )
        people = [user for user in people if user != self.doctor][:4]
        visits = list(
            Encounter.objects.filter(
                facility=self.facility,
                status=StatusChoices.in_progress.value,
                patient__deceased_datetime__isnull=True,
            )
            .select_related("patient", "facility")
            .order_by("patient_id", "pk")
            .distinct("patient_id")[:4]
        )
        if not self.doctor or len(people) < 4 or len(visits) < 4:  # noqa: PLR2004
            msg = "This hospital needs a doctor, four other people and four open visits"
            raise CommandError(msg)
        self.lab, self.second, *self.nurses = people
        now = care_now()
        self.count = 0
        given, kept, waiting, emergency = visits
        # The stock came this morning, before any of it was given out.
        self.now = now - timedelta(hours=3)
        with fixture_time(self.now):
            self.settings()
            self.stock()
            self.donors()
            self.keep(kept)
            request, unit = self.keep(given)
        self.given(request, unit)
        self.now = now
        self.ask(waiting, "platelets", "urgent", 6)
        self.emergency(emergency)
        return f"{self.count} fictional bags, 4 requests and 2 donors added"

    def bank(self, user):
        return Bank(self.facility, user)

    def settings(self):
        setup = self.bank(self.lab).setup
        if not setup.low_levels:
            setup.low_levels = LOW
        setup.licence = setup.licence or "DEMO-LICENCE (fictional)"
        setup.save()
        for component, amount in SAMPLE_PRICES.items():
            if Price.objects.filter(
                facility=self.facility, component=component
            ).exists():
                continue
            slug = f"f-{self.facility.external_id}-demo-blood-{component}"
            definition = ChargeItemDefinition.objects.filter(
                slug=slug
            ).first() or ChargeItemDefinition.objects.create(
                facility=self.facility,
                title=f"{COMPONENTS[component]}, one bag (sample price)",
                slug=slug,
                status="active",
                price_components=[
                    {"monetary_component_type": "base", "amount": str(amount)}
                ],
                can_edit_charge_item=False,
            )
            Price.objects.create(
                facility=self.facility, component=component, definition=definition
            )

    def bag(self, group, component, *, tested=True, days_old=3, **extra):
        """One donation with one bag, brought as far as a second person can."""
        self.count += 1
        collected = self.now - timedelta(days=days_old, hours=self.count % 5)
        # Shorter than the longest life allowed, and spread over some days.
        life = min(LONGEST_LIFE[component], 35) - self.count % 3
        donation = self.bank(self.lab).receive(
            ReceiveSpec(
                **{
                    "number": f"DEMO-D{self.count:03}",
                    "source": "centre",
                    "source_name": "Demo Blood Centre (fictional)",
                    "licence": "DEMO-0000",
                    "reference": FICTIONAL,
                    "collected_at": collected,
                    "group": group,
                    "bags": [
                        {
                            "bag_number": f"DEMO-B{self.count:03}",
                            "component": component,
                            "volume_ml": VOLUME[component],
                            "expires_at": collected + timedelta(days=life),
                            "storage": f"Demo fridge {1 + self.count % 2}",
                        }
                    ],
                    **extra,
                }
            )
        )
        if tested:
            self.screen(donation)
            self.bank(self.second).release(donation, group)
        return donation.units.get()

    def screen(self, donation, **reactive):
        bank = self.bank(self.lab)
        bank.screen(
            donation,
            {**dict.fromkeys(needed_tests(bank.setup), False), **reactive},
            from_label=True,
            method=FICTIONAL,
        )

    def stock(self):
        for component, counts in STOCK.items():
            days_old = 2 if component == "platelets" else 3
            for group, number in zip(GROUPS, counts, strict=True):
                for _ in range(number):
                    self.bag(group, component, days_old=days_old)
        # Expires in about two days.
        self.bag("O+", "red_cells", days_old=32)
        # Just arrived; tested and waiting for a second person; reactive.
        self.bag("A+", "red_cells", tested=False)
        self.screen(self.bag("B+", "red_cells", tested=False).donation)
        self.screen(self.bag("O+", "red_cells", tested=False).donation, hbsag=True)

    def donors(self):
        common = {"facility": self.facility, "created_by": self.lab}
        donor = Donor.objects.create(
            name="Demo Donor One", phone="00000 00001", sex="male", group="O+", **common
        )
        Donor.objects.create(
            name="Demo Donor Two",
            phone="00000 00002",
            sex="female",
            deferred=True,
            deferred_until=self.now.date() + timedelta(days=60),
            deferral_reason=f"{FICTIONAL}: low haemoglobin",
            **common,
        )
        self.bag("O+", "red_cells", source="own", donor=donor.external_id)

    def know_group(self, visit, group):
        """Two samples, by two nurses and tested by two people."""
        for nurse, tester in zip(self.nurses, (self.lab, self.second), strict=True):
            self.samples = getattr(self, "samples", 0) + 1
            bank = self.bank(tester)
            sample = bank.add_sample(
                visit,
                f"DEMO-S{self.samples:03}",
                self.now - timedelta(hours=4),
                nurse,
            )
            bank.test_group(sample, group)
        return sample

    def ask(self, visit, component, urgency, hours):
        return self.bank(self.nurses[0]).ask(
            visit,
            RequestSpec(
                encounter=visit.external_id,
                component=component,
                units=1,
                urgency=urgency,
                needed_by=self.now + timedelta(hours=hours),
                reason=FICTIONAL,
                consent=True,
                doctor=self.doctor.external_id,
            ),
        )

    def keep(self, visit):
        # The same group as at registration, so the demo starts without an alarm.
        group = registered_group(visit.patient) or "O+"
        sample = self.know_group(visit, group)
        request = self.ask(visit, "red_cells", "routine", 20)
        unit = self.bag(group, "red_cells")
        bank = self.bank(self.lab)
        bank.cross_match(unit, sample, compatible=True, method=FICTIONAL)
        bank.reserve(request, unit)
        return request, unit

    def give_out(self, request, unit, emergency=None):
        return self.bank(self.lab).give_out(
            request,
            unit,
            IssueSpec(
                unit=unit.external_id,
                bag_number=unit.bag_number,
                taken_by="Demo ward helper",
                looks_normal=True,
                emergency=emergency,
            ),
        )

    def given(self, request, unit):
        """A whole course with a small reaction, an hour after the stock came."""
        start = self.now + timedelta(hours=1)
        with fixture_time(start):
            issue = self.give_out(request, unit)
            for nurse in self.nurses:
                self.bank(nurse).bedside_check(issue, unit.bag_number)
        with fixture_time(start + timedelta(minutes=10)):
            self.bank(self.nurses[0]).start(issue)
        with fixture_time(start + timedelta(minutes=70)):
            self.bank(self.nurses[0]).react(
                issue,
                ReactionSpec(
                    kind="allergic",
                    action_taken=f"{FICTIONAL}: rash, stopped, doctor told",
                    stop=True,
                    given_ml=180,
                ),
            )

    def emergency(self, visit):
        request = self.ask(visit, "red_cells", "emergency", 0)
        self.give_out(
            request,
            self.bag("O-", "red_cells"),
            EmergencySpec(
                reason=f"{FICTIONAL}: heavy bleeding, no time for tests",
                doctor=self.doctor.external_id,
                signed_request=True,
            ),
        )
