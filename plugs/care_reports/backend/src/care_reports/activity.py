"""How busy the hospital was. Days are the hospital's own calendar days."""

from collections import Counter
from datetime import datetime, time, timedelta

from care.emr.models import Encounter, FacilityLocationEncounter
from care.utils.time_util import care_now
from care_beds.beds import beds_of, states_now
from care_theatre.models import SurgeryCase
from django.db.models import DateTimeField, F, Q, Value
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Cast, Coalesce, NullIf
from django.utils.timezone import localdate, make_aware

STAYS = ("imp", "obsenc")
EMERGENCY = "emer"
NEVER_HAPPENED = ("planned", "cancelled", "entered_in_error")
LEFT = ("discharged", "completed")
DIED = "exp"


def days_between(first, last):
    return [first + timedelta(days=n) for n in range((last - first).days + 1)]


def bounds(first, last):
    """From the first midnight up to, but not including, the one after the last day."""
    return (
        make_aware(datetime.combine(first, time.min)),
        make_aware(datetime.combine(last + timedelta(days=1), time.min)),
    )


def moment(key):
    """A date and time CARE keeps as text inside the visit's period."""
    text = NullIf(KeyTextTransform(key, "period"), Value(""))
    return Cast(text, DateTimeField())


def left_at(status_history):
    """When staff first recorded the patient leaving, if no end time was entered."""
    for step in (status_history or {}).get("history", []):
        if step.get("status") in LEFT:
            return datetime.fromisoformat(step["moved_at"])
    return None


def activity(facility, first, last):
    start, end = bounds(first, last)
    visits = (
        Encounter.objects.filter(facility=facility)
        .exclude(status__in=NEVER_HAPPENED)
        .annotate(began=Coalesce(moment("start"), F("created_date")))
    )
    counts = {name: Counter() for name in ("admissions", "outpatients", "emergencies")}
    for kind, began in visits.filter(began__gte=start, began__lt=end).values_list(
        "encounter_class", "began"
    ):
        name = "outpatients"
        if kind in STAYS:
            name = "admissions"
        elif kind == EMERGENCY:
            name = "emergencies"
        counts[name][localdate(began)] += 1

    # One visit is one discharge, though CARE marks it discharged and then completed.
    discharges, deaths, stay_days = Counter(), 0, []
    ended = visits.filter(encounter_class__in=STAYS, status__in=LEFT).annotate(
        ended=moment("end")
    )
    for row in ended.filter(
        Q(ended__gte=start, ended__lt=end) | Q(ended__isnull=True)
    ).values("began", "ended", "status_history", "hospitalization"):
        when = row["ended"] or left_at(row["status_history"])
        if not when or not start <= when < end:
            continue
        discharges[localdate(when)] += 1
        stay_days.append(max((when - row["began"]).total_seconds() / 86400, 0))
        if (row["hospitalization"] or {}).get("discharge_disposition") == DIED:
            deaths += 1

    surgeries = Counter(
        localdate(when)
        for when in SurgeryCase.objects.filter(facility=facility, status="completed")
        .annotate(when=Coalesce("actual_end", "scheduled_end"))
        .filter(when__gte=start, when__lt=end)
        .values_list("when", flat=True)
    )
    counts |= {"discharges": discharges, "surgeries": surgeries}
    days = days_between(first, last)
    in_beds = patients_in_beds(facility, days)
    return {
        "totals": {name: sum(found.values()) for name, found in counts.items()}
        | {
            "deaths": deaths,
            "average_stay_days": round(sum(stay_days) / len(stay_days), 1)
            if stay_days
            else None,
        },
        "days": [
            {
                "date": day,
                **{name: found[day] for name, found in counts.items()},
                "patients_in_beds": in_beds[day],
            }
            for day in days
        ],
    }


def patients_in_beds(facility, days):
    """The midnight count hospitals keep; for today, the count at this moment."""
    now = care_now()
    _, end = bounds(days[0], days[-1])
    stays = list(
        FacilityLocationEncounter.objects.filter(
            location__in=beds_of(facility),
            status__in=("active", "completed"),
            start_datetime__lt=end,
        ).values_list("start_datetime", "end_datetime")
    )
    found = {}
    for day in days:
        moment_ = min(bounds(day, day)[1], now)
        found[day] = (
            None
            if day > localdate(now)
            else sum(
                1
                for began, ended in stays
                if began < moment_ and (ended is None or ended >= moment_)
            )
        )
    return found


def beds_now(facility):
    groups, total = {}, Counter()
    for _, state, category in states_now(facility):
        key = category.pk if category else None
        group = groups.setdefault(
            key,
            {
                "name": category.name if category else None,
                "order": (category is None, category.sort_index if category else 0),
                "states": Counter(),
            },
        )
        group["states"][state] += 1
        total[state] += 1

    def describe(states):
        return {
            "total": sum(states.values()),
            **{
                state: states[state]
                for state in (
                    "occupied",
                    "reserved",
                    "cleaning",
                    "out_of_use",
                    "free",
                )
            },
        }

    return {
        **describe(total),
        "categories": [
            {"name": g["name"], **describe(g["states"])}
            for g in sorted(groups.values(), key=lambda g: g["order"])
        ],
    }
