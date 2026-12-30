"""Daily bed charges.

The day of admission is charged when the patient gets a bed. After that, each
midnight the patient is still in a bed adds that day. The day of leaving is not
charged, so a stay costs its number of nights, and at least one day.
A day is charged at the price of the bed held at midnight; the first day at the
price of the first bed.
"""

import logging
from datetime import datetime, time, timedelta

from care.emr.models import Encounter, FacilityLocationEncounter
from care.emr.resources.charge_item.apply_charge_item_definition import (
    apply_charge_item_definition,
)
from care.utils.time_util import care_now
from django.db import transaction
from django.utils.timezone import localdate, make_aware

from care_beds.beds import CategoryFinder
from care_beds.models import BedDay, today

logger = logging.getLogger(__name__)
NOT_CHARGED = ("cancelled", "entered_in_error")
# How far back the nightly job looks for patients who have since left.
CATCH_UP = timedelta(days=30)


def midnight_after(day):
    return make_aware(datetime.combine(day + timedelta(days=1), time.min))


def stays_of(encounter):
    return list(
        FacilityLocationEncounter.objects.filter(
            encounter=encounter,
            status__in=("active", "completed"),
            location__form="bd",
        )
        .select_related("location")
        .order_by("start_datetime", "pk")
    )


def due_days(stays, until):
    """(date, bed, moment) for every day that should have been charged by `until`."""
    if not stays:
        return
    first = localdate(stays[0].start_datetime)
    if first > until:
        return
    yield first, stays[0].location, stays[0].start_datetime
    day = first + timedelta(days=1)
    while day < until:
        midnight = midnight_after(day)
        in_bed = [
            s
            for s in stays
            if s.start_datetime < midnight
            and (s.end_datetime is None or s.end_datetime >= midnight)
        ]
        if in_bed:
            yield day, in_bed[-1].location, midnight
        day += timedelta(days=1)


def charge_encounter(encounter_id, finder=None):
    """Add every missing day. Safe to repeat. Returns how many were added."""
    with transaction.atomic():
        encounter = (
            Encounter.objects.select_for_update(of=("self",))
            .select_related("patient", "facility")
            .get(pk=encounter_id)
        )
        if encounter.status in NOT_CHARGED:
            return 0
        stays = stays_of(encounter)
        done = set(
            BedDay.objects.filter(encounter=encounter).values_list("date", flat=True)
        )
        finder = finder or CategoryFinder(encounter.facility_id)
        added = 0
        for day, bed, moment in due_days(stays, today()):
            category = finder(bed)
            if (
                day in done
                or not category
                or not category.charge_definition
                or category.charge_definition.status != "active"
                or moment < category.charge_from
            ):
                continue
            item = apply_charge_item_definition(
                category.charge_definition,
                encounter.patient,
                encounter.facility,
                encounter=encounter,
                quantity=1,
            )
            item.description = f"{category.name}, bed {bed.name}, {day:%d %b %Y}"
            item.save()
            BedDay.objects.create(
                encounter=encounter,
                date=day,
                bed=bed,
                category=category,
                charge_item=item,
            )
            added += 1
        return added


def charge_everyone():
    encounters = (
        FacilityLocationEncounter.objects.filter(
            location__form="bd", status__in=("active", "completed")
        )
        .exclude(end_datetime__lt=care_now() - CATCH_UP)
        .values_list("encounter_id", "encounter__facility_id")
        .distinct()
    )
    finders, added = {}, 0
    for encounter_id, facility_id in encounters:
        finder = finders.setdefault(facility_id, CategoryFinder(facility_id))
        if not finder.links:
            continue
        try:
            added += charge_encounter(encounter_id, finder)
        except Exception:
            # One bad record must not stop everyone else's bill.
            logger.exception("Bed charge failed for encounter %s", encounter_id)
    return added
