"""The rules for trips. Everything here needs a transaction.

Rows are always locked in this order: trip, vehicle, people. So two dispatchers can
never wait for each other.
"""

from datetime import timedelta

from care.utils.shortcuts import get_object_or_404
from care.utils.time_util import care_now
from care_shifts.roster import lock_people, members
from django.db import IntegrityError, transaction
from django.db.models import Max, Min
from django.utils.timezone import localdate, localtime
from rest_framework.exceptions import ValidationError

from care_ambulance import billing
from care_ambulance.errors import Conflict
from care_ambulance.models import (
    ASSIGNED,
    CANCELLED,
    FINISHED,
    LEFT,
    LIVE,
    OPEN,
    OUT,
    REQUESTED,
    STEPS,
    CrewMember,
    Trip,
    TripCrew,
    TripEvent,
    Vehicle,
)

# How long before a certificate or service runs out the warning starts.
WARN_DAYS = 30
# A reading further ahead than this is taken for a typing mistake.
MOST_KM = 5000
PAPERS = {
    "insurance_until": "insurance",
    "fitness_until": "fitness certificate",
    "pollution_until": "pollution certificate",
    "service_due": "service",
}


def clock(moment):
    return f"{localtime(moment):%-d %b, %-I:%M %p}"


def note(trip, user, what, text=""):
    TripEvent.objects.create(
        trip=trip, what=what, note=text, created_by=user, updated_by=user
    )


def lock_trip(facility, external_id):
    return get_object_or_404(
        Trip.objects.select_for_update(no_key=True, of=("self",)).filter(
            facility=facility
        ),
        external_id=external_id,
    )


def lock_vehicle(facility, external_id):
    return get_object_or_404(
        Vehicle.objects.select_for_update(no_key=True, of=("self",)).filter(
            facility=facility
        ),
        external_id=external_id,
    )


def papers(vehicle, day):
    """What has run out by this day, what soon will, and what was never entered."""
    expired, soon, missing = [], [], []
    for field in PAPERS:
        last = getattr(vehicle, field)
        if last is None:
            missing.append(field)
        elif last < day:
            expired.append(field)
        elif last <= day + timedelta(days=WARN_DAYS):
            soon.append(field)
    return {"expired": expired, "soon": soon, "missing": missing}


def check_papers(vehicle, day, reason):
    expired = papers(vehicle, day)["expired"]
    if expired and not reason:
        names = ", ".join(PAPERS[field] for field in expired)
        msg = f"Out of date: {names}. Enter a reason to use this vehicle anyway"
        raise ValidationError(msg)
    return expired


def clashes(rows, start, until):
    """Of these live rows, those that keep someone or something busy then.

    A trip still out after it should be back keeps them busy now, too.
    """
    now = care_now()
    return [
        row
        for row in rows
        if (row["start"] < until and start < row["until"])
        or (row["out"] and row["until"] <= start <= now)
    ]


def vehicle_rows(vehicles, skip=None):
    return [
        {**row, "out": row.pop("status") in OUT}
        for row in Trip.objects.filter(vehicle__in=vehicles, status__in=LIVE)
        .exclude(pk=skip)
        .order_by("start")
        .values("vehicle", "start", "until", "status")
    ]


def people_rows(users, skip=None):
    return list(
        TripCrew.objects.filter(user__in=users, live=True)
        .exclude(trip=skip)
        .order_by("start")
        .values("user", "start", "until", "out")
    )


def busy_text(rows):
    row = rows[0]
    if row["out"] and row["until"] <= care_now():
        return "still out on a trip"
    return f"on another trip {clock(row['start'])} to {clock(row['until'])}"


def refuse_clash(name, rows, start, until):
    if found := clashes(rows, start, until):
        msg = f"{name} is {busy_text(found)}"
        raise Conflict(msg)


def save(trip, user, *people):
    """Save a trip and its crew's copy of it. The database has the last word."""
    trip.updated_by = user
    try:
        with transaction.atomic():
            if people:
                TripCrew.objects.filter(trip=trip).update(deleted=True, live=False)
            trip.save()
            for job, person in people:
                TripCrew.objects.create(
                    trip=trip,
                    user=person,
                    job=job,
                    start=trip.start,
                    until=trip.until,
                    created_by=user,
                    updated_by=user,
                )
            keep_crew_in_step(trip)
    except IntegrityError as error:
        raise Conflict(
            "The vehicle or a crew member has another trip at that time"
        ) from error


def keep_crew_in_step(trip):
    if trip.start:
        TripCrew.objects.filter(trip=trip).update(
            start=trip.start,
            until=trip.until,
            live=trip.status in LIVE,
            out=trip.status in OUT,
        )


def find_crew(facility, external_id):
    member = (
        CrewMember.objects.filter(
            facility=facility,
            user__external_id=external_id,
            user__in=members(facility),
        )
        .select_related("user")
        .first()
    )
    if not member:
        raise ValidationError("This person is not on the ambulance crew list")
    return member


def name_of(user):
    return user.get_full_name() or user.username


def assign(trip, facility, data, user):
    changing = trip.status == ASSIGNED
    if trip.status != REQUESTED and not changing:
        raise Conflict("This trip has already started or ended")
    if changing and not data.change:
        raise Conflict("Someone else has already assigned this trip")
    vehicle = lock_vehicle(facility, data.vehicle)
    driver = find_crew(facility, data.driver)
    helper = data.helper and find_crew(facility, data.helper)
    crew = [person for person in (driver, helper) if person]
    lock_people([person.user for person in crew])
    day = localdate(data.start)
    if not driver.may_drive:
        msg = f"{name_of(driver.user)} may not drive an ambulance"
        raise ValidationError(msg)
    if driver.licence_until < day:
        msg = f"The driving licence of {name_of(driver.user)} has run out"
        raise ValidationError(msg)
    if vehicle.state != Vehicle.AVAILABLE and data.start <= care_now():
        msg = f"{vehicle.registration} is not in use now"
        raise Conflict(msg)
    expired = check_papers(vehicle, day, data.expired_reason)
    refuse_clash(
        vehicle.registration,
        vehicle_rows([vehicle], trip.pk),
        data.start,
        data.until,
    )
    for person in crew:
        refuse_clash(
            name_of(person.user),
            people_rows([person.user], trip.pk),
            data.start,
            data.until,
        )
    trip.vehicle = vehicle
    trip.start, trip.until = data.start, data.until
    trip.expired_reason = data.expired_reason if expired else ""
    trip.status = ASSIGNED
    trip.assigned_at = care_now()
    people = [(TripCrew.DRIVER, driver.user)]
    if helper:
        people.append((TripCrew.HELPER, helper.user))
    save(trip, user, *people)
    text = ", ".join([vehicle.registration, *(name_of(p.user) for p in crew)])
    if trip.expired_reason:
        text += f". Used out of date: {trip.expired_reason}"
    note(trip, user, "changed" if changing else ASSIGNED, text)


def check_reading(value, least, message):
    if value < least:
        msg = f"{message} ({least} km)"
        raise ValidationError(msg)
    if value - least > MOST_KM:
        msg = (
            f"That is {value - least} km more than the last reading. Check it, "
            "or ask an administrator to correct the vehicle's reading"
        )
        raise ValidationError(msg)


def do_step(trip, facility, data, user):
    if trip.status not in LIVE or STEPS[STEPS.index(trip.status) + 1] != data.step:
        raise Conflict("This trip has moved on. Look at its current step")
    now = care_now()
    text = ""
    if data.step in (LEFT, FINISHED):
        vehicle = lock_vehicle(facility, trip.vehicle.external_id)
    if data.step == LEFT:
        text = leave(trip, vehicle, data, now)
    trip.status = data.step
    setattr(trip, f"{data.step}_at", now)
    if data.step == FINISHED:
        check_reading(
            data.odometer,
            trip.odometer_start,
            "The reading must not be less than at the start",
        )
        trip.odometer_end = data.odometer
        move_reading(vehicle, data.odometer, user)
        billing.fix_price(trip)
    save(trip, user)
    note(trip, user, data.step, text)


def leave(trip, vehicle, data, now):
    if vehicle.state != Vehicle.AVAILABLE:
        msg = f"{vehicle.registration} is not in use now"
        raise Conflict(msg)
    reason = data.expired_reason or trip.expired_reason
    expired = check_papers(vehicle, localdate(now), reason)
    check_reading(
        data.odometer,
        vehicle.odometer,
        "The reading must not be less than the last one of this vehicle",
    )
    crew = [person.user for person in trip.crew.select_related("user")]
    lock_people(crew)
    if any(row["out"] for row in vehicle_rows([vehicle], trip.pk)):
        msg = f"{vehicle.registration} is still out on another trip"
        raise Conflict(msg)
    if any(row["out"] for row in people_rows(crew, trip.pk)):
        raise Conflict("Someone in this crew is still out on another trip")
    # Leaving early uses the vehicle early. Leaving late does not free it.
    trip.start = min(trip.start, now)
    trip.odometer_start = data.odometer
    if expired and data.expired_reason:
        trip.expired_reason = data.expired_reason
        return f"Used out of date: {data.expired_reason}"
    return ""


def move_reading(vehicle, value, user):
    if value > vehicle.odometer:
        vehicle.odometer = value
        vehicle.updated_by = user
        vehicle.save(update_fields=["odometer", "updated_by", "modified_date"])


def undo_step(trip, reason, user):
    """Take back a step pressed by mistake. Not those with a reading."""
    undone = trip.status
    if undone not in OUT[1:]:
        raise Conflict("This step cannot be taken back")
    setattr(trip, f"{undone}_at", None)
    trip.status = STEPS[STEPS.index(undone) - 1]
    save(trip, user)
    note(trip, user, "undone", f"{undone.replace('_', ' ')}: {reason}")


def change_until(trip, until, user):
    if trip.status not in LIVE:
        raise Conflict("This trip has ended")
    if until <= max(care_now(), trip.start):
        raise ValidationError("Choose a time that is still to come")
    lock_vehicle(trip.facility, trip.vehicle.external_id)
    crew = [person.user for person in trip.crew.select_related("user")]
    lock_people(crew)
    refuse_clash(
        trip.vehicle.registration,
        vehicle_rows([trip.vehicle], trip.pk),
        trip.start,
        until,
    )
    for person in crew:
        refuse_clash(name_of(person), people_rows([person], trip.pk), trip.start, until)
    trip.until = until
    save(trip, user)
    note(trip, user, "back_by", clock(until))


def cancel(trip, facility, data, user):
    """Also for a finished trip that should not count. Its charge goes with it."""
    if trip.status not in (*OPEN, FINISHED):
        raise Conflict("This trip is already cancelled")
    if trip.status in OUT:
        vehicle = lock_vehicle(facility, trip.vehicle.external_id)
        if data.odometer is not None:
            check_reading(
                data.odometer,
                trip.odometer_start,
                "The reading must not be less than at the start",
            )
            trip.odometer_end = data.odometer
        move_reading(vehicle, trip.odometer_end or trip.odometer_start, user)
    billing.take_off_bill(trip, user)
    trip.status = CANCELLED
    trip.cancelled_at = care_now()
    trip.cancel_reason = data.reason
    save(trip, user)
    note(trip, user, CANCELLED, data.reason)


def correct_reading(trip, facility, data, user):
    """Put a mistyped reading right, without breaking the trips before and after."""
    if trip.odometer_start is None or trip.status == CANCELLED:
        raise Conflict("This trip has no reading to correct")
    if billing.is_charged(trip):
        raise Conflict("Take the trip off the bill first")
    finished = trip.status == FINISHED
    if finished != (data.end is not None):
        raise ValidationError("Enter the readings this trip already has")
    vehicle = lock_vehicle(facility, trip.vehicle.external_id)
    others = Trip.objects.filter(vehicle=vehicle).exclude(pk=trip.pk)
    before = others.filter(left_at__lt=trip.left_at).aggregate(
        end=Max("odometer_end"), start=Max("odometer_start")
    )
    after = others.filter(left_at__gt=trip.left_at).aggregate(
        least=Min("odometer_start")
    )["least"]
    least = max(before["end"] or 0, before["start"] or 0)
    if not finished:
        least = max(least, vehicle.odometer)
    if data.start < least:
        msg = f"The reading before this trip was {least} km"
        raise ValidationError(msg)
    last = data.start if data.end is None else data.end
    if after is not None and last > after:
        msg = f"A later trip started at {after} km"
        raise ValidationError(msg)
    if finished:
        check_reading(
            data.end, data.start, "The reading must not be less than at the start"
        )
    old = trip.odometer_start, trip.odometer_end
    trip.odometer_start, trip.odometer_end = data.start, data.end
    if finished:
        if vehicle.odometer == old[1]:
            vehicle.odometer = data.end
            vehicle.updated_by = user
            vehicle.save(update_fields=["odometer", "updated_by", "modified_date"])
        billing.recalculate(trip)
    save(trip, user)
    note(trip, user, "reading", f"{old[0]} to {old[1]} km before. {data.reason}")
