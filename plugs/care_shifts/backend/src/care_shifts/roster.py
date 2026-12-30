"""Who works in a hospital, and the rules for giving them shifts and leave."""

from collections import defaultdict
from datetime import datetime, timedelta

from care.emr.models import FacilityLocation
from care.emr.models.organization import FacilityOrganizationUser
from care.users.models import User
from django.db.models import Q
from django.utils.timezone import make_aware
from rest_framework.exceptions import APIException

from care_shifts.models import Duty, Leave

# Less rest than this between two shifts gets a warning. It is never refused.
SHORT_REST = timedelta(hours=8)
PLACES = ("wa", "ro")


class Conflict(APIException):
    status_code = 409
    default_code = "conflict"
    default_detail = "The roster has changed. Look at it again"


def members(facility):
    """Everyone who can be given a shift here. System accounts cannot."""
    return User.objects.filter(
        pk__in=FacilityOrganizationUser.objects.filter(
            organization__facility=facility, organization__deleted=False
        ).values("user"),
        is_active=True,
        deleted=False,
        is_service_account=False,
    )


def places(facility):
    return FacilityLocation.objects.filter(
        facility=facility, form__in=PLACES, status="active"
    )


def staff_list(facility):
    jobs, departments = defaultdict(set), defaultdict(set)
    for user, job, department, kind in FacilityOrganizationUser.objects.filter(
        organization__facility=facility, organization__deleted=False
    ).values_list("user", "role__name", "organization__name", "organization__org_type"):
        jobs[user].add(job)
        if kind != "root":
            departments[user].add(department)
    return [
        {
            **person(user),
            "jobs": sorted(jobs[user.pk]),
            "departments": sorted(departments[user.pk]),
        }
        for user in members(facility).order_by("first_name", "last_name", "username")
    ]


def person(user):
    return {
        "id": str(user.external_id),
        "name": user.get_full_name() or user.username,
        "username": user.username,
    }


def lock_people(users):
    """Shifts and leave are two tables, so one lock per person keeps them in step.

    Always in the same order, or two bulk changes could wait for each other.
    """
    ids = {user.pk for user in users}
    return list(
        User.objects.select_for_update(no_key=True, of=("self",))
        .filter(pk__in=ids)
        .order_by("pk")
    )


def times(shift, day):
    end_day = day if shift.end_time > shift.start_time else day + timedelta(days=1)
    return (
        make_aware(datetime.combine(day, shift.start_time)),
        make_aware(datetime.combine(end_day, shift.end_time)),
    )


def place(facility, wanted, by):
    """Give out shifts: (user, shift, location, day). Needs a transaction.

    Those that clash are left out and returned with the reason, so one clash does
    not lose the rest of the week.
    """
    if not wanted:
        return [], [], []
    users = lock_people([user for user, *_ in wanted])
    days = [day for *_, day in wanted]
    around = timedelta(days=2)
    busy, away = defaultdict(list), defaultdict(list)
    for user, start, end in Duty.objects.filter(
        user__in=users, day__range=(min(days) - around, max(days) + around)
    ).values_list("user", "start", "end"):
        busy[user].append((start, end))
    for leave in Leave.objects.filter(
        user__in=users,
        status=Leave.APPROVED,
        first__lte=max(days),
        last__gte=min(days),
    ):
        away[leave.user_id].append((leave.first, leave.last))
    added, skipped, warnings = [], [], []
    for user, shift, location, day in sorted(wanted, key=lambda item: item[3]):
        start, end = times(shift, day)
        note = {"name": person(user)["name"], "day": day, "shift": shift.name}
        if any(first <= day <= last for first, last in away[user.pk]):
            skipped.append({**note, "why": "leave"})
        elif any(start < e and s < end for s, e in busy[user.pk]):
            skipped.append({**note, "why": "busy"})
        else:
            if any(
                start - SHORT_REST < e and s < end + SHORT_REST
                for s, e in busy[user.pk]
            ):
                warnings.append(note)
            busy[user.pk].append((start, end))
            added.append(
                Duty(
                    facility=facility,
                    user=user,
                    shift=shift,
                    location=location,
                    day=day,
                    start=start,
                    end=end,
                    created_by=by,
                    updated_by=by,
                )
            )
    Duty.objects.bulk_create(added)
    return added, skipped, warnings


def duties_during(leave):
    """Shifts that start on a day of the leave, in this hospital."""
    return Duty.objects.filter(
        facility=leave.facility_id,
        user=leave.user_id,
        day__range=(leave.first, leave.last),
    ).select_related("shift", "location")


def live_leave(facility, first, last):
    return (
        Leave.objects.filter(facility=facility, first__lte=last, last__gte=first)
        .filter(Q(status=Leave.APPROVED) | Q(status=Leave.REQUESTED))
        .select_related("user")
        .order_by("first", "pk")
    )
