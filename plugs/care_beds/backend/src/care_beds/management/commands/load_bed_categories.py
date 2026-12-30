"""Sample bed categories and prices for the demo hospitals. Safe to run again.

The amounts are placeholders; set the hospital's own prices before real use.
"""

from care.emr.models import (
    ChargeItemDefinition,
    FacilityLocation,
    FacilityLocationOrganization,
    ResourceCategory,
)
from care.facility.models import Facility
from django.core.management.base import BaseCommand
from django.db import transaction

from care_beds.models import BedCategory, LocationCategory

# name, colour, price title, price slug, price, description, facilities
CATEGORIES = [
    ("General Ward", "green", "General ward bed, per day", "bed-general-ward", 1500,
     "Shared ward with nursing care", ["Shared room", "Shared bathroom", "Meals"]),
    ("Semi-Private", "blue", "Semi-private room, per day", "bed-semi-private", 2500,
     "Two or three patients in a room", ["Curtained bed", "Attached bathroom", "TV", "Meals"]),
    ("Private", "purple", "Private room, per day", "bed-private", 4000,
     "One patient in a room", ["Single room", "Attached bathroom", "AC", "TV", "Sofa for a relative"]),
    ("Deluxe", "amber", "Deluxe room, per day", "bed-deluxe", 6500,
     "Large single room with extra comfort", ["Large room", "AC", "Smart TV", "Fridge", "Relative's bed", "Wi-Fi"]),
    ("ICU", "rose", "ICU bed, per day", "bed-icu", 8000,
     "Intensive care", ["Monitor", "Ventilator ready", "Nurse day and night"]),
    ("Emergency and Observation", "teal", "Emergency or observation bed, per day", "bed-emergency", 2000,
     "Short stays", ["Monitor", "Doctor on site"]),
]  # fmt: skip
WARDS = {
    "Intensive Care Unit": "ICU",
    "Cardiac Care Unit": "ICU",
    "Emergency Department": "Emergency and Observation",
    "Short-stay Observation Unit": "Emergency and Observation",
    "Surgical Ward": "Semi-Private",
    "Maternity Ward": "Private",
    "Paediatric Ward": "Semi-Private",
}
SUITES = {"Private": ("PVT", 6), "Deluxe": ("DLX", 4)}
HOSPITALS = ("Demo General Hospital", "Demo Specialty Hospital")


class Command(BaseCommand):
    help = "Add sample bed categories, prices and a premium wing to the demo hospitals"

    @transaction.atomic
    def handle(self, *args, **options):
        for facility in Facility.objects.filter(name__in=HOSPITALS):
            self.load(facility)

    def load(self, facility):
        group = ResourceCategory.objects.filter(
            facility=facility, title="Bed and Room Charges"
        ).first()
        by_name = {}
        for order, row in enumerate(CATEGORIES):
            name, color, title, slug, price, description, amenities = row
            definition = ChargeItemDefinition.objects.filter(
                facility=facility, slug=f"f-{facility.external_id}-{slug}"
            ).first()
            if not definition:
                definition = ChargeItemDefinition(
                    facility=facility,
                    title=title,
                    slug=slug,
                    status="active",
                    category=group,
                    description="Sample price. Replace with the hospital's own price.",
                    price_components=[
                        {"monetary_component_type": "base", "amount": str(price)}
                    ],
                    can_edit_charge_item=True,
                )
                definition.slug = definition.calculate_slug()
                definition.save()
            by_name[name], _ = BedCategory.objects.get_or_create(
                facility=facility,
                name=name,
                defaults={
                    "color": color,
                    "description": description,
                    "amenities": amenities,
                    "sort_index": order,
                    "charge_definition": definition,
                },
            )
        self.add_premium_wing(facility, by_name)
        wards = FacilityLocation.objects.filter(
            facility=facility,
            pk__in=FacilityLocation.objects.filter(facility=facility, form="bd").values(
                "parent"
            ),
        ).exclude(name="Premium Wing")
        for ward in wards:
            LocationCategory.objects.get_or_create(
                location=ward,
                defaults={"category": by_name[WARDS.get(ward.name, "General Ward")]},
            )
        self.stdout.write(f"{facility.name}: {len(by_name)} categories")

    def add_premium_wing(self, facility, by_name):
        """The demo wards have no single rooms, so add a wing that does."""
        sample = (
            FacilityLocation.objects.filter(
                facility=facility, form="wa", name="Surgical Ward"
            ).first()
            or FacilityLocation.objects.filter(
                facility=facility, form="wa", has_beds=True
            ).first()
        )
        if not sample:
            return
        common = {
            "facility": facility,
            "status": "active",
            "operational_status": "U",
            "system_availability_status": "available",
        }
        wing = FacilityLocation.objects.filter(
            facility=facility, name="Premium Wing"
        ).first()
        if not wing:
            wing = FacilityLocation.objects.create(
                **common,
                name="Premium Wing",
                description="Private and deluxe rooms (demo)",
                form="wa",
                mode="kind",
                parent=sample.parent,
            )
            for link in FacilityLocationOrganization.objects.filter(location=sample):
                FacilityLocationOrganization.objects.create(
                    location=wing, organization=link.organization
                )
        for name, (prefix, count) in SUITES.items():
            for number in range(1, count + 1):
                bed_name = f"{prefix}-{number:02d}"
                bed = FacilityLocation.objects.filter(
                    parent=wing, name=bed_name
                ).first()
                if not bed:
                    bed = FacilityLocation.objects.create(
                        **common,
                        name=bed_name,
                        description=f"{name} room (demo)",
                        form="bd",
                        mode="instance",
                        parent=wing,
                        sort_index=number,
                    )
                LocationCategory.objects.get_or_create(
                    location=bed, defaults={"category": by_name[name]}
                )
