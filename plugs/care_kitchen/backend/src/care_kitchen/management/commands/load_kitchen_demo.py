"""Sample diets, meal times and diet orders for patients now in the hospital.

Safe to repeat. The price is a placeholder; the hospital must set its own.
"""

from datetime import time, timedelta

from care.emr.models import ChargeItemDefinition, Encounter
from care.facility.models import Facility
from care.utils.time_util import care_now
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.timezone import localdate

from care_kitchen.kitchen import BED_CLASSES, IN_HOSPITAL
from care_kitchen.models import (
    DietOrder,
    DietType,
    ExtraMeal,
    MealTime,
    NothingByMouth,
)

DIETS = ("Normal", "Soft", "Liquid", "Diabetic", "Low salt", "High protein")
# Name, served at, cut-off. The breakfast cut-off is the evening before.
MEALS = (
    ("Breakfast", time(8), time(21)),
    ("Lunch", time(13), time(11)),
    ("Tea", time(16, 30), time(15)),
    ("Dinner", time(20), time(18)),
)
# Diet, food choice, foods to avoid, instructions. Used in turn.
ORDERS = (
    ("Normal", "non_vegetarian", "", ""),
    ("Diabetic", "vegetarian", "", "No sugar in tea"),
    ("Soft", "vegetarian", "Peanuts (sample)", ""),
    ("Low salt", "egg", "", "Send curd separately"),
    ("Normal", "jain", "", "No onion, garlic or potato"),
    ("High protein", "non_vegetarian", "Prawns (sample)", ""),
    ("Liquid", "vegetarian", "", "Small portions"),
)
# One patient in this many has no order, to show the warning.
FORGOTTEN = 8


class Command(BaseCommand):
    help = "Add sample diets, meal times, diet orders and one visitor meal."

    def add_arguments(self, parser):
        parser.add_argument("--facility", required=True, help="The hospital's id")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("This is sample data, so it needs DEBUG=True")
        facility = Facility.objects.filter(external_id=options["facility"]).first()
        if not facility:
            raise CommandError("No hospital has this id")
        price = self.price(facility)
        diets = {
            name: DietType.objects.get_or_create(facility=facility, name=name)[0]
            for name in DIETS
        }
        meals = {
            name: MealTime.objects.get_or_create(
                facility=facility,
                name=name,
                defaults={
                    "serve_time": serve,
                    "cutoff_time": cutoff,
                    "visitor_price": None if name == "Tea" else price,
                },
            )[0]
            for name, serve, cutoff in MEALS
        }
        visits = list(
            Encounter.objects.filter(
                facility=facility,
                status__in=IN_HOSPITAL,
                encounter_class__in=BED_CLASSES,
            ).order_by("pk")
        )
        ordered = set(
            DietOrder.objects.filter(encounter__in=visits).values_list(
                "encounter", flat=True
            )
        )
        new = []
        for number, visit in enumerate(visits, start=1):
            if visit.pk in ordered or number % FORGOTTEN == 0:
                continue
            name, choice, avoid, instructions = ORDERS[number % len(ORDERS)]
            new.append(
                DietOrder(
                    encounter=visit,
                    diet=diets[name],
                    diet_name=name,
                    choice=choice,
                    avoid=avoid,
                    instructions=instructions,
                    start=care_now(),
                )
            )
        DietOrder.objects.bulk_create(new)
        self.special_cases(facility, visits, meals["Dinner"])
        self.stdout.write(
            f"{len(diets)} diets, {len(meals)} meal times, {len(new)} new diet orders "
            f"for {len(visits)} admitted patients"
        )

    def special_cases(self, facility, visits, dinner):
        """Two patients with nothing by mouth from now, and one visitor meal."""
        now = care_now()
        for visit, hours in zip(visits[1:3], (24, None), strict=False):
            if not NothingByMouth.objects.filter(encounter=visit).exists():
                NothingByMouth.objects.create(
                    encounter=visit,
                    start=now,
                    end=now + timedelta(hours=hours) if hours else None,
                    reason="Sample reason, only for doctors and nurses",
                )
        if visits and not ExtraMeal.objects.filter(facility=facility).exists():
            ExtraMeal.objects.create(
                facility=facility,
                encounter=visits[0],
                meal=dinner,
                day=localdate(),
                choice="vegetarian",
                note="Sample: for the patient's sister",
            )

    def price(self, facility):
        slug = f"f-{facility.external_id}-kitchen-visitor-meal"
        found = ChargeItemDefinition.objects.filter(slug=slug).first()
        return found or ChargeItemDefinition.objects.create(
            facility=facility,
            title="Visitor meal (sample price)",
            slug=slug,
            status="active",
            description="Sample price. Replace with the hospital's own price.",
            price_components=[{"monetary_component_type": "base", "amount": "120"}],
            can_edit_charge_item=True,
        )
