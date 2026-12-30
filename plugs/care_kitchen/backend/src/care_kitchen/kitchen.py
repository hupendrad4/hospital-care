"""What each patient should get at one meal.

The list, the labels, the totals and every "mark as" button all use `rows_for`, so they
cannot disagree about who eats what.
"""

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from care.emr.models import (
    AllergyIntolerance,
    Encounter,
    FacilityLocation,
    FacilityLocationEncounter,
)
from django.db.models import Prefetch, Q
from django.utils.timezone import localdate, make_aware
from rest_framework.exceptions import APIException

from care_kitchen.models import DietOrder, MealTime, NothingByMouth, Tray, TrayStep

# The same as care_beds, so both agree on who is in the hospital.
IN_HOSPITAL = ("in_progress", "on_hold")
BED_CLASSES = ("imp", "obsenc", "emer")

SERVE, HOLD, NO_DIET, LEFT = "serve", "nothing_by_mouth", "no_diet", "left"


class Conflict(APIException):
    status_code = 409
    default_code = "conflict"
    default_detail = "This has changed. Look at it again"


def is_admitted(encounter):
    return encounter.status in IN_HOSPITAL and encounter.encounter_class in BED_CLASSES


def lock_visits(queryset):
    """Diet orders, trays and extra meals of a visit all wait for this one lock.

    A tray has no row before it is first marked, so the tray itself cannot be locked.
    """
    return list(
        queryset.select_for_update(no_key=True, of=("self",))
        .select_related("patient")
        .order_by("pk")
    )


# Meal times


@dataclass
class Sitting:
    """One meal on one day."""

    meal: MealTime
    day: datetime.date
    serve: datetime
    cutoff: datetime
    # When the next meal is served, or midnight.
    end: datetime

    def moment(self, now):
        """When to judge what the patient may eat.

        Before the meal that is the serving time. After it, it is now, so that food
        still waiting is stopped when nothing by mouth begins.
        """
        return min(max(self.serve, now), self.end - timedelta(microseconds=1))


def meals_of(facility):
    return (
        MealTime.objects.filter(facility=facility)
        .select_related("visitor_price")
        .order_by("serve_time", "name")
    )


def at(day, clock):
    return make_aware(datetime.combine(day, clock))


def sitting(meal, day, meals):
    evening_before = meal.cutoff_time > meal.serve_time
    later = [m.serve_time for m in meals if m.serve_time > meal.serve_time]
    return Sitting(
        meal=meal,
        day=day,
        serve=at(day, meal.serve_time),
        cutoff=at(day - timedelta(days=evening_before), meal.cutoff_time),
        end=at(day, min(later)) if later else at(day + timedelta(days=1), time.min),
    )


def meal_to_show(meals, day, now):
    """The meal the kitchen is working on: the last one past its cut-off."""
    started = [m for m in meals if sitting(m, day, meals).cutoff <= now]
    return (started or meals)[-1 if started else 0]


def past_cutoff(visit, now, start, end=None):
    """Meals the kitchen has begun, that a change from `start` to `end` affects."""
    meals = list(meals_of(visit.facility_id))
    today = localdate(now)
    served = set(
        Tray.objects.filter(
            encounter=visit, day=today, status__in=(Tray.DELIVERED, Tray.NOT_EATEN)
        ).values_list("meal", flat=True)
    )
    names = []
    for day in (today, today + timedelta(days=1)):
        for meal in meals:
            s = sitting(meal, day, meals)
            moment = max(s.serve, now)
            if (
                s.cutoff <= now < s.end
                and start <= moment
                and (end is None or end > moment)
                and not (day == today and meal.pk in served)
            ):
                names.append(meal.name)
    return names


# What is known about each patient


def orders_at(encounters, moment):
    """The diet in force for each visit: the newest order that has started."""
    return {
        order.encounter_id: order
        for order in DietOrder.objects.filter(
            encounter__in=encounters, start__lte=moment
        ).order_by("pk")
    }


def holds_at(encounters, moment):
    return {
        hold.encounter_id: hold
        for hold in NothingByMouth.objects.filter(
            Q(end__isnull=True) | Q(end__gt=moment),
            encounter__in=encounters,
            withdrawn=False,
            start__lte=moment,
        )
    }


def food_allergies(patients):
    """Food allergies in CARE that still count, from any visit."""
    found = defaultdict(list)
    for allergy in (
        AllergyIntolerance.objects.filter(
            patient__in=patients, category="food", copied_from__isnull=True
        )
        .exclude(clinical_status__in=("inactive", "resolved"))
        .exclude(verification_status__in=("refuted", "entered_in_error"))
        .order_by("pk")
    ):
        found[allergy.patient_id].append(allergy)
    return found


def allergy_name(allergy):
    code = allergy.code or {}
    return code.get("display") or code.get("code") or "Food allergy, ask the nurse"


def beds_now(encounters):
    """Where each patient is at this moment, as {visit: place}."""
    links = {}
    for link in (
        FacilityLocationEncounter.objects.filter(
            encounter__in=encounters, status="active"
        )
        .select_related("location")
        .order_by("start_datetime", "pk")
    ):
        old = links.get(link.encounter_id)
        # A patient can also be linked to a room or a theatre. The bed counts.
        if not old or link.location.form == "bd" or old.form != "bd":
            links[link.encounter_id] = link.location
    above = {
        location.pk: location
        for location in FacilityLocation.objects.filter(
            pk__in={pk for loc in links.values() for pk in loc.parent_cache}
        )
    }
    return {pk: place_of(location, above) for pk, location in links.items()}


def place_of(location, above):
    parents = [above[pk] for pk in reversed(location.parent_cache) if pk in above]
    if location.form == "bd":
        ward = next(
            (p for p in parents if p.form == "wa"), parents[0] if parents else None
        )
        # A bed name such as "1" says little without its room.
        rooms = [p.name for p in parents if p.form == "ro" and p is not ward]
        bed = ", ".join([*reversed(rooms), location.name])
    else:
        ward, bed = location, ""
    return {
        "id": str(location.external_id),
        "ward": ward.name if ward else "",
        "bed": bed,
        "sort": location.sort_index,
    }


NOWHERE = {"id": "", "ward": "", "bed": "", "sort": 0}


def plate_of(order, allergies):
    return {
        "diet": order.diet_name if order else "",
        "choice": order.choice if order else "",
        "avoid": order.avoid if order else "",
        "instructions": order.instructions if order else "",
        "allergies": sorted({allergy_name(a) for a in allergies}),
    }


# The list


@dataclass
class Row:
    encounter: Encounter
    tray: Tray | None
    state: str
    plate: dict
    place: dict
    hold: NothingByMouth | None = None
    changes: tuple = ()
    late: bool = False
    # Nothing by mouth now, but over by the serving time. Prepare, do not deliver yet.
    wait: NothingByMouth | None = None

    @property
    def status(self):
        return self.tray.status if self.tray else Tray.TO_PREPARE

    @property
    def stamp(self):
        """Changes whenever anything the kitchen acts on changes.

        The screen sends it back, so nobody can mark a meal they have not seen.
        """
        seen = [
            self.state,
            self.plate,
            self.place["id"],
            str(self.hold.external_id) if self.hold else "",
            self.status,
            len(self.tray.steps.all()) if self.tray else 0,
        ]
        return hashlib.sha256(json.dumps(seen, sort_keys=True).encode()).hexdigest()[
            :16
        ]


def trays_of(facility, meal, day):
    return (
        Tray.objects.filter(facility=facility, meal=meal, day=day)
        .select_related("encounter__patient")
        .prefetch_related(
            Prefetch(
                "steps",
                TrayStep.objects.select_related("created_by").order_by("pk"),
            )
        )
    )


def rows_for(facility, sit, now, only=None):
    """Every patient this meal concerns. `only` limits it to some visits."""
    trays = trays_of(facility, sit.meal, sit.day)
    if only is not None:
        trays = trays.filter(encounter__in=only)
    trays = {tray.encounter_id: tray for tray in trays}
    if sit.day < localdate(now):
        # Who was here on an earlier day is not known, only what was marked.
        rows = [
            Row(t.encounter, t, SERVE, t.plate, t.place)
            for t in trays.values()
            if t.status != Tray.TO_PREPARE
        ]
        return sorted(rows, key=in_order)

    visits = Encounter.objects.filter(facility=facility).filter(
        Q(
            status__in=IN_HOSPITAL,
            encounter_class__in=BED_CLASSES,
            # Someone who came after a meal was over did not miss it.
            created_date__lt=sit.end,
        )
        | Q(pk__in=trays)
    )
    if only is not None:
        visits = visits.filter(pk__in=only)
    visits = list(visits.select_related("patient"))
    pks = [visit.pk for visit in visits]
    moment = sit.moment(now)
    orders, holds = orders_at(pks, moment), holds_at(pks, moment)
    # Trays can go out before the serving time, when the patient may still not eat.
    early = sit.day == localdate(now) and now < sit.serve
    waits = holds_at(pks, now) if early else {}
    beds = beds_now(pks)
    allergies = food_allergies({visit.patient_id for visit in visits})
    rows = []
    for visit in visits:
        row = row_of(
            visit,
            trays.get(visit.pk),
            orders.get(visit.pk),
            holds.get(visit.pk),
            beds.get(visit.pk, NOWHERE),
            allergies[visit.patient_id],
        )
        if row:
            if row.state == SERVE and row.status in (Tray.TO_PREPARE, Tray.PREPARED):
                row.wait = waits.get(visit.pk)
            row.late = bool(
                row.state != LEFT
                and row.status in (Tray.TO_PREPARE, Tray.PREPARED)
                and any(
                    item and item.created_date > sit.cutoff
                    for item in (orders.get(visit.pk), row.hold)
                )
            )
            rows.append(row)
    return sorted(rows, key=in_order)


def row_of(visit, tray, order, hold, place, allergies):
    status = tray.status if tray else Tray.TO_PREPARE
    here = is_admitted(visit)
    if status == Tray.DELIVERED:
        return Row(visit, tray, SERVE, tray.plate, tray.place)
    if not here:
        if status == Tray.TO_PREPARE:
            return None
        changes = ("left",) if status == Tray.PREPARED else ()
        return Row(visit, tray, LEFT, tray.plate, tray.place, changes=changes)
    if status == Tray.NOT_EATEN and not hold:
        return Row(visit, tray, SERVE, tray.plate, tray.place)
    plate = plate_of(order, allergies)
    state = HOLD if hold else SERVE if order else NO_DIET
    changes = []
    if status == Tray.PREPARED:
        if hold:
            changes.append("nothing_by_mouth")
        if plate != tray.plate:
            changes.append("diet")
        if place["id"] != tray.place["id"]:
            changes.append("bed")
    return Row(visit, tray, state, plate, place, hold, tuple(changes))


def in_order(row):
    # Patients without a ward come last, so they stand out.
    return (
        not row.place["ward"],
        row.place["ward"],
        row.place["sort"],
        row.place["bed"],
        row.encounter.pk,
    )


# Marking trays

# From which statuses a tray can be given each status.
STEPS = {
    Tray.PREPARED: (Tray.TO_PREPARE, Tray.PREPARED, Tray.DELIVERED),
    Tray.DELIVERED: (Tray.PREPARED,),
    Tray.NOT_EATEN: (Tray.PREPARED, Tray.DELIVERED),
    Tray.TO_PREPARE: (Tray.PREPARED, Tray.NOT_EATEN),
}
REFUSALS = {
    "changed": "This meal has changed. Look at the list again",
    "done": "Someone has already marked this meal",
    "wait": "Nothing by mouth until later. Do not deliver this meal yet",
    "step": "This cannot be done from the meal's present status",
    HOLD: "Nothing by mouth: do not give this patient food",
    NO_DIET: "This patient has no diet order. Ask the nurse",
    LEFT: "This patient has left the hospital",
}


def why_not(row, target, seen):
    """Why a tray cannot be given this status, or None."""
    if row is None:
        return LEFT
    making = target == Tray.PREPARED and row.status != Tray.DELIVERED
    checks = (
        ("done", row.status == target and not row.changes),
        ("changed", row.stamp != seen),
        ("step", row.status not in STEPS[target]),
        (row.state, (making or target == Tray.DELIVERED) and row.state != SERVE),
        ("changed", target == Tray.DELIVERED and row.changes),
        ("wait", target == Tray.DELIVERED and row.wait),
    )
    return next((why for why, applies in checks if applies), None)


def mark(facility, sit, now, target, seen, by, reason=""):
    """Give many trays one status. `seen` is {visit: stamp}. Needs the visits locked.

    Those that cannot be marked are left out and returned with the reason.
    """
    rows = {
        row.encounter.pk: row
        for row in rows_for(facility, sit, now, only=[visit.pk for visit in seen])
    }
    new, old, skipped = [], [], []
    for visit, stamp in seen.items():
        row = rows.get(visit.pk)
        if why := why_not(row, target, stamp):
            skipped.append({"name": visit.patient.name, "why": why})
            continue
        tray = row.tray or Tray(
            facility=facility,
            encounter=visit,
            meal=sit.meal,
            day=sit.day,
            created_by=by,
        )
        if target == Tray.PREPARED and tray.status != Tray.DELIVERED:
            tray.plate, tray.place = row.plate, row.place
        tray.status = target
        tray.updated_by = by
        tray.modified_date = now
        (old if row.tray else new).append(tray)
    Tray.objects.bulk_create(new)
    Tray.objects.bulk_update(
        old, ["status", "plate", "place", "updated_by", "modified_date"]
    )
    TrayStep.objects.bulk_create(
        TrayStep(tray=tray, status=target, reason=reason, created_by=by, updated_by=by)
        for tray in [*new, *old]
    )
    return len(new) + len(old), skipped
