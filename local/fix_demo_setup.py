"""Correct three faults in the demo setup data. Safe to run again after reloading the demo data.

    docker exec -i care-backend-1 python manage.py shell < local/fix_demo_setup.py

1. Hospitals were filed under the state (Kerala), so patients who search by district
   (Ernakulam) found none.
2. Some lab tests listed a panel and also each of its parts, so every result was asked for twice.
3. Tests only described the normal range, so a result outside it had no label. Values below
   or above the existing limits are now marked Low or High. No limit is changed.
"""

from django.db import transaction

from care.emr.models import Organization
from care.emr.models.activity_definition import ActivityDefinition
from care.emr.models.observation_definition import ObservationDefinition
from care.facility.models import Facility


def fix_regions():
    for district in Organization.objects.filter(
        org_type="govt", name="Ernakulam", parent__name="Kerala"
    ):
        for facility in Facility.objects.filter(
            geo_organization=district.parent, address__contains=district.name
        ):
            facility.geo_organization = district
            facility.save()
            print("Region:", facility.name, "->", district.name)


def result_code(item):
    return ((item or {}).get("code") or {}).get("code")


def fix_repeated_results():
    for activity in ActivityDefinition.objects.all():
        required = activity.observation_result_requirements
        definitions = list(ObservationDefinition.objects.filter(id__in=required))
        singles = {(d.code or {}).get("code") for d in definitions if not d.component}
        repeated = [
            d.id
            for d in definitions
            if d.component and {result_code(c) for c in d.component} <= singles
        ]
        if repeated:
            activity.observation_result_requirements = [
                pk for pk in required if pk not in repeated
            ]
            activity.save(update_fields=["observation_result_requirements"])
            print("Lab test:", activity.title, "removed repeated panel", repeated)


def add_low_and_high(qualified_ranges):
    """Label values outside a lone normal range. Returns True if anything was added."""
    changed = False
    for rule in qualified_ranges or []:
        ranges = rule.get("ranges") or []
        if len(ranges) != 1 or rule.get("default_interpretation"):
            continue
        normal = ranges[0]
        if (normal.get("interpretation") or {}).get("display") != "Normal":
            continue
        low, high = normal.get("min"), normal.get("max")
        # The normal range stays first, so a value exactly on a limit is Normal.
        if low is not None and float(low) > 0:
            ranges.append(
                {"max": low, "interpretation": {"display": "Low", "highlight": True}}
            )
            changed = True
        if high is not None:
            ranges.append(
                {"min": high, "interpretation": {"display": "High", "highlight": True}}
            )
            changed = True
    return changed


def fix_missing_labels():
    for definition in ObservationDefinition.objects.all():
        parts = [definition.qualified_ranges] + [
            part.get("qualified_ranges") for part in definition.component or []
        ]
        if any([add_low_and_high(part) for part in parts]):
            definition.save(update_fields=["qualified_ranges", "component"])
            print("Low/High labels:", definition.title)


with transaction.atomic():
    fix_regions()
    fix_repeated_results()
    fix_missing_labels()
print("Done")
