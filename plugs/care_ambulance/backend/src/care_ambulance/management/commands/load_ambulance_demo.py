"""Sample ambulances, crew, prices and trips. Safe to repeat.

Everything is made up: number plates, names, phone numbers, places and prices.
"""

from datetime import timedelta

from care.emr.models import ChargeItemDefinition, ResourceCategory
from care.facility.models import Facility
from care.utils.time_util import care_now
from care_shifts.roster import members
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.timezone import localdate

from care_ambulance import trips
from care_ambulance.models import (
    FINISHED,
    CrewMember,
    Trip,
    TripPrice,
    Vehicle,
)

MARK = "ambulance_demo"
OXYGEN, STRETCHER, KIT = "Oxygen cylinder", "Stretcher", "First aid kit"
# Plate, kind, equipment, odometer, days until each paper runs out.
VEHICLES = (
    ("DEMO-AMB-1", "basic", [OXYGEN, STRETCHER, KIT], 42_150, (210, 300, 120, 45)),
    (
        "DEMO-AMB-2",
        "advanced",
        [OXYGEN, STRETCHER, KIT, "Ventilator", "Defibrillator", "Suction machine"],
        18_320,
        (12, 260, 90, 60),
    ),
    ("DEMO-VAN-3", "transport", ["Wheelchair", KIT], 77_400, (150, 200, -4, 30)),
    ("DEMO-HEARSE-4", "hearse", ["Freezer box"], 31_005, (90, 180, 75, 100)),
)
# Kind, price list title, base price, kilometres included, each kilometre after.
PRICES = (
    ("basic", "Basic ambulance trip", 800, 10, 20),
    ("advanced", "Advanced ambulance trip", 2500, 10, 45),
    ("transport", "Patient transport trip", 500, 10, 15),
    ("hearse", "Hearse trip", 1000, 10, 25),
)
# Who, and whether they may drive.
CREW = (("care-staff", True), ("care-lab-ajith", True), ("care-nurse-jincy", False))


class Command(BaseCommand):
    help = "Add sample ambulances, crew, prices and trips."

    def add_arguments(self, parser):
        parser.add_argument("--facility", required=True, help="The hospital's id")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("This is sample data, so it needs DEBUG=True")
        self.facility = Facility.objects.filter(external_id=options["facility"]).first()
        if not self.facility:
            raise CommandError("No hospital has this id")
        self.now = care_now()
        vans = [self.vehicle(*row) for row in VEHICLES]
        for row in PRICES:
            self.price(*row)
        crew = self.crew()
        made = 0
        if not Trip.objects.filter(facility=self.facility, meta__has_key=MARK).exists():
            made = self.make_trips(vans, crew)
        self.stdout.write(
            f"{len(vans)} vehicles, {len(crew)} crew, {len(PRICES)} prices, "
            f"{made} trips added"
        )

    def vehicle(self, registration, kind, equipment, odometer, days):
        today = localdate()
        vehicle, _ = Vehicle.objects.get_or_create(
            facility=self.facility,
            registration=registration,
            defaults={
                "kind": kind,
                "equipment": equipment,
                "odometer": odometer,
                **{
                    field: today + timedelta(days=n)
                    for field, n in zip(trips.PAPERS, days, strict=True)
                },
            },
        )
        return vehicle

    def price(self, kind, title, base, included_km, per_km):
        slug = f"f-{self.facility.external_id}-ambulance-{kind}"
        definition = ChargeItemDefinition.objects.filter(
            facility=self.facility, slug=slug
        ).first() or ChargeItemDefinition.objects.create(
            facility=self.facility,
            title=title,
            slug=slug,
            status="active",
            category=self.price_group(),
            description="Sample price. Replace with the hospital's own price.",
            price_components=[{"monetary_component_type": "base", "amount": str(base)}],
        )
        TripPrice.objects.get_or_create(
            facility=self.facility,
            kind=kind,
            defaults={
                "charge_definition": definition,
                "included_km": included_km,
                "per_km": per_km,
            },
        )

    def price_group(self):
        """The price list screen shows items by group."""
        slug = f"f-{self.facility.external_id}-ambulance-charges"
        fields = {"facility": self.facility, "slug": slug}
        return ResourceCategory.objects.filter(
            **fields
        ).first() or ResourceCategory.objects.create(
            **fields,
            title="Ambulance",
            resource_type="charge_item_definition",
            resource_sub_type="other",
        )

    def crew(self):
        people = {user.username: user for user in members(self.facility)}
        found = {}
        for username, drives in CREW:
            if user := people.get(username):
                CrewMember.objects.get_or_create(
                    facility=self.facility,
                    user=user,
                    defaults={
                        "may_drive": drives,
                        "licence_until": localdate() + timedelta(days=400)
                        if drives
                        else None,
                    },
                )
                found[username] = user
        return found

    def call(self, number, kind, urgency, place, ago, wanted=None, reason=""):
        to_here = kind == "to_hospital"
        return Trip.objects.create(
            facility=self.facility,
            kind=kind,
            urgency=urgency,
            caller_name=f"Demo Caller {number}",
            caller_phone=f"+91 90000 0040{number}",
            patient_name=f"Demo Patient {number}",
            pickup=place if to_here else self.facility.name,
            drop=self.facility.name if to_here else place,
            reason=reason,
            ahead=wanted is not None,
            wanted_at=self.now + wanted if wanted else self.now - ago,
            requested_at=self.now - ago,
            meta={MARK: number},
        )

    def make_trips(self, vans, crew):
        def ago(**time):
            return timedelta(**time)

        rows = [
            self.call(1, "to_hospital", "emergency", "12 Sample Road", ago(minutes=6),
                      reason="Chest pain (fictional)"),
            self.call(2, "home", "routine", "Demo Nagar, House 8", ago(minutes=40),
                      reason="Discharged today (fictional)"),
            self.call(3, "transfer", "urgent", "Example Heart Centre", ago(hours=3),
                      wanted=timedelta(days=1), reason="Heart scan (fictional)"),
            self.call(4, "to_hospital", "urgent", "Sample Bus Stand", ago(minutes=30),
                      reason="Fall (fictional)"),
            self.call(5, "to_hospital", "emergency", "Demo Market", ago(days=1),
                      reason="Breathing trouble (fictional)"),
            self.call(6, "home", "routine", "Example Colony", ago(days=2)),
            self.call(7, "to_hospital", "urgent", "Sample Lake Road", ago(days=1)),
        ]  # fmt: skip
        drivers = [crew[name] for name, drives in CREW if drives and name in crew]
        if drivers:
            helper = crew.get("care-nurse-jincy")
            self.run(rows[3], vans[0], drivers[0], helper)
            self.run(rows[4], vans[1], drivers[-1], None, km=18)
            self.run(rows[5], vans[2], drivers[0], None, km=9)
        rows[6].cancel_reason = "Family brought the patient by car"
        rows[6].cancelled_at = rows[6].requested_at + timedelta(minutes=5)
        rows[6].status = "cancelled"
        rows[6].save()
        return len(rows)

    def run(self, trip, vehicle, driver, helper, km=None):
        """On its way to the patient, or finished if it has a distance."""
        called = trip.requested_at
        crew = [("driver", driver), *([("helper", helper)] if helper else [])]
        trip.vehicle = vehicle
        trip.start = trip.assigned_at = called + timedelta(minutes=2)
        trip.until = called + timedelta(hours=2)
        trip.left_at = called + timedelta(minutes=5)
        trip.odometer_start = vehicle.odometer
        trip.status = "left"
        if km is not None:
            trip.reached_at = called + timedelta(minutes=19)
            trip.picked_up_at = called + timedelta(minutes=27)
            trip.arrived_at = called + timedelta(minutes=48)
            trip.finished_at = called + timedelta(minutes=70)
            trip.odometer_end = vehicle.odometer + km
            trip.status = FINISHED
            trip.expired_reason = (
                "No other vehicle was free (fictional)"
                if trips.papers(vehicle, localdate(called))["expired"]
                else ""
            )
            trips.move_reading(vehicle, trip.odometer_end, None)
            trips.billing.fix_price(trip)
        trips.save(trip, None, *crew)
