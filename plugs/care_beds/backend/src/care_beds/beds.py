"""What state a bed is in, and the rules for giving it to someone."""

from datetime import timedelta

from care.emr.models import FacilityLocation, FacilityLocationEncounter
from care.utils.time_util import care_now
from django.db.models import Q
from rest_framework.exceptions import APIException

from care_beds.models import BedBooking, BedCategory, LocationCategory

ACTIVE = "active"
BOOKED = "booked"

FREE, OCCUPIED, RESERVED, CLEANING, OUT_OF_USE = (
    "free",
    "occupied",
    "reserved",
    "cleaning",
    "out_of_use",
)
# CARE's (HL7) codes: H housekeeping, K contaminated, C closed, I isolated.
MANUAL = {"H": CLEANING, "K": CLEANING, "C": OUT_OF_USE, "I": OUT_OF_USE}
CODE = {CLEANING: "H", OUT_OF_USE: "C", FREE: "U"}
REFUSALS = {
    CLEANING: "This bed is being cleaned. Mark it ready first",
    OUT_OF_USE: "This bed is out of use",
}


class Conflict(APIException):
    status_code = 409
    default_code = "conflict"
    default_detail = "This conflicts with the current state of the bed"


def beds_of(facility):
    return FacilityLocation.objects.filter(
        facility=facility, form="bd", mode="instance", status="active"
    )


def uses_bed_board(facility_id):
    """The rules start once a hospital has set up its bed categories."""
    return BedCategory.objects.filter(facility_id=facility_id).exists()


def lock_bed(pk):
    """Queue everyone who wants this bed; whoever is second sees the first's work."""
    return FacilityLocation.objects.select_for_update(of=("self",)).get(pk=pk)


class CategoryFinder:
    """A bed's own category, or else that of the nearest ward above it."""

    def __init__(self, facility_id):
        self.links = {
            link.location_id: link.category
            for link in LocationCategory.objects.filter(
                location__facility_id=facility_id
            ).select_related("category__charge_definition")
        }

    def __call__(self, bed):
        for pk in (bed.pk, bed.parent_id, *reversed(bed.parent_cache)):
            if pk in self.links:
                return self.links[pk]
        return None


def digits(phone):
    return "".join(c for c in phone or "" if c.isdigit())[-10:]


def is_for(booking, patient):
    """Reception often books by phone, before the patient has a record."""
    if booking.patient_id:
        return booking.patient_id == patient.pk
    return bool(digits(booking.phone_number)) and digits(
        booking.phone_number
    ) == digits(patient.phone_number)


def state_of(bed, *, has_patient, is_held, is_now=True):
    manual = MANUAL.get(bed.operational_status)
    if has_patient:
        return OCCUPIED
    if manual == OUT_OF_USE or (manual == CLEANING and is_now):
        return manual
    return RESERVED if is_held else FREE


def states_now(facility):
    """Each bed with its state at this moment and its category."""
    now = care_now()
    beds = list(beds_of(facility))
    pks = [bed.pk for bed in beds]
    taken = set(
        FacilityLocationEncounter.objects.filter(
            location__in=pks, status=ACTIVE
        ).values_list("location_id", flat=True)
    )
    held = set(
        BedBooking.objects.filter(
            bed__in=pks, status=BOOKED, start__lte=now, end__gt=now
        ).values_list("bed_id", flat=True)
    )
    category_of = CategoryFinder(facility.pk)
    for bed in beds:
        state = state_of(bed, has_patient=bed.pk in taken, is_held=bed.pk in held)
        yield bed, state, category_of(bed)


def current_booking(bed, now=None):
    now = now or care_now()
    return BedBooking.objects.filter(
        bed=bed, status=BOOKED, start__lte=now, end__gt=now
    ).first()


def check_can_take(bed, encounter, *, booking=None, ignore=None):
    """Raise unless this patient may be put in this (locked) bed now."""
    others = FacilityLocationEncounter.objects.filter(location=bed, status=ACTIVE)
    if ignore:
        others = others.exclude(pk=ignore)
    if others.exists():
        raise Conflict("Another patient is already in this bed")
    if refusal := REFUSALS.get(MANUAL.get(bed.operational_status)):
        raise Conflict(refusal)
    held = current_booking(bed)
    if held and held != booking and not is_for(held, encounter.patient):
        raise Conflict("This bed is booked for someone else")
    return booking or held or early_booking(bed, encounter.patient)


def early_booking(bed, patient):
    """The booking of someone who has come a few hours before it starts."""
    now = care_now()
    coming = BedBooking.objects.filter(
        bed=bed, status=BOOKED, start__gt=now, start__lte=now + timedelta(days=1)
    ).order_by("start")
    return next((b for b in coming if is_for(b, patient)), None)


def overlapping(start, end):
    return Q(start__lt=end, end__gt=start)
