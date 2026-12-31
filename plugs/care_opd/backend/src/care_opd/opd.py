"""Today's outpatients, built on CARE's own bookings, queues and tokens."""

from datetime import timedelta

from care.emr.api.viewsets.scheduling.availability import (
    SlotViewSet,
    lock_create_appointment,
)
from care.emr.models.scheduling import TokenBooking, TokenSlot
from care.emr.models.scheduling.schedule import Availability
from care.emr.models.scheduling.token import (
    Token,
    TokenCategory,
    TokenQueue,
    TokenSubQueue,
)
from care.emr.resources.encounter.constants import StatusChoices
from care.emr.resources.scheduling.schedule.spec import (
    SchedulableResourceTypeOptions,
    SlotTypeOptions,
)
from care.emr.resources.scheduling.slot.spec import (
    CANCELLED_STATUS_CHOICES,
    BookingStatusChoices,
)
from care.emr.resources.scheduling.token.spec import TokenStatusOptions
from care.emr.resources.scheduling.token_sub_queue.spec import (
    TokenSubQueueStatusOptions,
)
from care.utils.time_util import care_now
from django.db.models import F
from django.utils.timezone import localdate, localtime
from rest_framework.exceptions import APIException, ValidationError

PRACTITIONER = SchedulableResourceTypeOptions.practitioner.value
ACTIVE = TokenSubQueueStatusOptions.active.value

CREATED = TokenStatusOptions.CREATED.value
RECALL = TokenStatusOptions.UNFULFILLED.value
IN_PROGRESS = TokenStatusOptions.IN_PROGRESS.value
FULFILLED = TokenStatusOptions.FULFILLED.value
GONE = (TokenStatusOptions.CANCELLED.value, TokenStatusOptions.ENTERED_IN_ERROR.value)

EXPECTED, WAITING, INSIDE, DONE, MISSED = (
    "expected",
    "waiting",
    "with_doctor",
    "done",
    "missed",
)

EVERY = (EXPECTED, WAITING, INSIDE, DONE, MISSED)


class Conflict(APIException):
    status_code = 409
    default_code = "conflict"
    default_detail = "This has changed. Look at the list again"


def state_of(token, booking):
    """Where the patient is now, or None when they do not belong on today's list."""
    if booking:
        if booking.status in CANCELLED_STATUS_CHOICES:
            return None
        if booking.status == BookingStatusChoices.noshow.value:
            return MISSED
        if booking.status == BookingStatusChoices.fulfilled.value:
            return DONE
    if token:
        return {FULFILLED: DONE, IN_PROGRESS: INSIDE}.get(token.status, WAITING)
    if booking.status == BookingStatusChoices.in_consultation.value:
        return INSIDE
    return EXPECTED


def live(token):
    """None for a token that was given back or never should have been."""
    return token if token and not token.deleted and token.status not in GONE else None


def label(token):
    return f"{token.category.shorthand}-{token.number}"


def doctor_name(user):
    name = user.get_full_name().strip() or user.username
    prefix = (getattr(user, "prefix", None) or "").strip()
    return (
        f"{prefix} {name}"
        if prefix and not name.lower().startswith(prefix.lower())
        else name
    )


def todays(resources, day=None):
    """(resource id, token, booking, state) of everyone on these doctors' lists."""
    day = day or localdate()
    people = "patient", "category", "sub_queue", "queue"
    bookings = TokenBooking.objects.filter(
        token_slot__resource__in=resources, token_slot__start_datetime__date=day
    ).select_related(
        "patient",
        "token_slot",
        "associated_encounter",
        "charge_item__paid_invoice",
        *(f"token__{x}" for x in people),
    )
    rows, seen = [], set()
    for booking in bookings:
        token = live(booking.token)
        if token:
            seen.add(token.pk)
        rows.append((booking.token_slot.resource_id, token, booking))
    alone = (
        Token.objects.filter(queue__resource__in=resources, queue__date=day)
        .exclude(pk__in=seen)
        .exclude(status__in=GONE)
        .select_related(
            *people,
            "booking__token_slot",
            "booking__associated_encounter",
            "booking__charge_item__paid_invoice",
        )
    )
    rows += [(token.queue.resource_id, token, token.booking) for token in alone]
    return [
        (*row, state) for row in rows if (state := state_of(row[1], row[2])) is not None
    ]


def order(row):
    """Those the doctor asked to see again first, then by token, then by time."""
    _, token, booking, _ = row
    return (
        not (token and token.status == RECALL),
        token.created_date.timestamp() if token else 0,
        booking.token_slot.start_datetime.timestamp() if booking else 0,
    )


def room_of(resource, create=False):
    room = (
        TokenSubQueue.objects.filter(resource=resource, status=ACTIVE)
        .order_by("created_date")
        .first()
    )
    if not room and create:
        room = TokenSubQueue.objects.create(
            facility=resource.facility, resource=resource, name="OPD", status=ACTIVE
        )
    return room


def queue_today(resource):
    """The doctor's list for today: the same choice CARE makes for a booking."""
    known = TokenQueue.objects.filter(resource=resource, date=localdate())
    queue = known.order_by("-is_primary", "created_date").first()
    return queue or TokenQueue.objects.create(
        facility=resource.facility,
        resource=resource,
        date=localdate(),
        name="System Generated",
        system_generated=True,
        is_primary=True,
    )


def category_for(resource):
    known = TokenCategory.objects.filter(
        facility=resource.facility, resource_type=resource.resource_type
    )
    return known.order_by(
        "-default", "created_date"
    ).first() or TokenCategory.objects.create(
        facility=resource.facility,
        resource_type=resource.resource_type,
        name="OPD",
        shorthand="OP",
        default=True,
    )


def give_token(resource, patient, booking, user):
    """Needs the doctor's lock and a transaction."""
    queue, category = queue_today(resource), category_for(resource)
    token = Token.objects.create(
        facility=resource.facility,
        queue=queue,
        category=category,
        number=Token.get_next_number(queue, category),
        status=CREATED,
        booking=booking,
        patient=patient,
        created_by=user,
        updated_by=user,
    )
    if booking:
        booking.token = token
        booking.status = BookingStatusChoices.checked_in.value
        booking.updated_by = user
        booking.save(update_fields=["token", "status", "updated_by", "modified_date"])
    return token


def next_free_slot(resource):
    """The earliest place left today, so the visit gets its usual fee."""
    SlotViewSet.get_slots_for_day_handler(
        resource.facility.external_id,
        {
            "resource_type": PRACTITIONER,
            "resource_id": str(resource.user.external_id),
            "day": localdate(),
        },
    )
    return (
        TokenSlot.objects.filter(
            resource=resource,
            start_datetime__date=localdate(),
            end_datetime__gt=care_now() + timedelta(seconds=1),
            allocated__lt=F("availability__tokens_per_slot"),
        )
        .select_related("availability__schedule", "resource")
        .order_by("start_datetime")
        .first()
    )


def extra_place(resource):
    """The day is full or over, but the patient is here and pays the usual fee.

    Belongs to the doctor's timetable, so that CARE adds the fee and knows the free
    revisit days. One place only, so nobody can book it from outside.
    """
    today, now = localdate(), localtime()
    hours = (
        Availability.objects.filter(
            schedule__resource=resource,
            schedule__deleted=False,
            schedule__valid_from__date__lte=today,
            schedule__valid_to__date__gte=today,
            slot_type=SlotTypeOptions.appointment.value,
            tokens_per_slot__gte=1,
        )
        # A timetable with a fee first.
        .order_by(F("schedule__charge_item_definition").asc(nulls_last=True), "pk")
        .first()
    )
    if not hours:
        return None
    midnight = now.replace(hour=23, minute=59, second=59, microsecond=0)
    return TokenSlot.objects.create(
        resource=resource,
        availability=hours,
        start_datetime=now,
        end_datetime=max(
            min(now + timedelta(minutes=hours.slot_size_in_minutes or 5), midnight),
            now + timedelta(seconds=1),
        ),
        allocated=hours.tokens_per_slot - 1,
    )


def book_now(resource, patient, user):
    slot = next_free_slot(resource) or extra_place(resource)
    return lock_create_appointment(slot, patient, user, "") if slot else None


def _booking(token, status, user):
    if token.booking and token.booking.status not in CANCELLED_STATUS_CHOICES:
        token.booking.status = status.value
        token.booking.updated_by = user or token.booking.updated_by
        token.booking.save(update_fields=["status", "updated_by", "modified_date"])


def _move(token, status, user):
    token.status = status
    token.updated_by = user or token.updated_by
    token.save()
    if status != IN_PROGRESS:
        TokenSubQueue.objects.filter(current_token=token).update(current_token=None)


def inside(resource, but=None):
    return (
        Token.objects.filter(
            queue__resource=resource, queue__date=localdate(), status=IN_PROGRESS
        )
        .exclude(pk=but.pk if but else None)
        # Already closed from the patient's file.
        .exclude(
            booking__status__in=[
                BookingStatusChoices.fulfilled.value,
                BookingStatusChoices.noshow.value,
            ]
        )
        .select_related("booking", "category", "patient")
    )


def call(token, resource, user, finish_current=False):
    if token.status not in (CREATED, RECALL):
        raise Conflict
    for other in inside(resource, token):
        if not finish_current:
            message = f"Token {label(other)} is still with the doctor"
            raise Conflict(message)
        finish(other, user)
    room = room_of(resource, create=True)
    token.sub_queue = room
    _move(token, IN_PROGRESS, user)
    room.current_token = token
    room.save(update_fields=["current_token", "modified_date"])
    _booking(token, BookingStatusChoices.in_consultation, user)


def finish(token, user):
    _move(token, FULFILLED, user)
    _booking(token, BookingStatusChoices.fulfilled, user)


def back_to_waiting(token, user):
    """Called too early, sent for a test, or marked done by mistake."""
    visit = token.booking and token.booking.associated_encounter
    if visit and visit.status in (
        StatusChoices.completed.value,
        StatusChoices.discharged.value,
    ):
        raise ValidationError("The doctor has closed this visit in the patient's file")
    if token.status not in (IN_PROGRESS, FULFILLED):
        raise Conflict
    _move(token, RECALL, user)
    _booking(token, BookingStatusChoices.checked_in, user)


def left(token, user):
    """Took a token but went away before seeing the doctor."""
    if token.status not in (CREATED, RECALL):
        raise Conflict
    _booking(token, BookingStatusChoices.noshow, user)
    _move(token, TokenStatusOptions.CANCELLED.value, user)
