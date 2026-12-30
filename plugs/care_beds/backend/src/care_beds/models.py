from care.emr.models.base import EMRBaseModel
from care.utils.time_util import care_now
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import (
    ArrayField,
    DateTimeRangeField,
    RangeBoundary,
    RangeOperators,
)
from django.db import models
from django.db.models import F, Func, Q
from django.utils.timezone import localdate

BED = "emr.FacilityLocation"


def today():
    return localdate(care_now())


class Period(Func):
    function = "TSTZRANGE"
    output_field = DateTimeRangeField()


class BedCategory(EMRBaseModel):
    """A class of bed, such as General or Deluxe. Its price is in the price list."""

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    name = models.CharField(max_length=80)
    description = models.CharField(max_length=255, blank=True, default="")
    amenities = ArrayField(models.CharField(max_length=60), default=list, blank=True)
    color = models.CharField(max_length=20, default="slate")
    sort_index = models.PositiveSmallIntegerField(default=0)
    # One day in this bed. Without it the bed is shown with no price and not charged.
    charge_definition = models.ForeignKey(
        "emr.ChargeItemDefinition",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    # Nothing before this is ever charged, so patients who are already here when the
    # prices are set up get no back-bill.
    charge_from = models.DateTimeField(default=care_now)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "name"],
                condition=Q(deleted=False),
                name="beds_category_name_once",
            )
        ]

    def __str__(self):
        return self.name


class LocationCategory(EMRBaseModel):
    """The category of a ward (for all its beds) or of one bed."""

    location = models.OneToOneField(
        BED, on_delete=models.CASCADE, related_name="bed_category_link"
    )
    category = models.ForeignKey(
        BedCategory, on_delete=models.PROTECT, related_name="links"
    )

    def __str__(self):
        return f"{self.location_id}: {self.category_id}"


class BedBooking(EMRBaseModel):
    """A bed kept for someone for a period. It stops holding the bed at `end`."""

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    bed = models.ForeignKey(BED, on_delete=models.PROTECT, related_name="bookings")
    patient = models.ForeignKey(
        "emr.Patient",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="bed_bookings",
    )
    # Kept even with no patient record: people phone before they are registered.
    patient_name = models.CharField(max_length=200)
    phone_number = models.CharField(max_length=20)
    start = models.DateTimeField()
    end = models.DateTimeField()
    status = models.CharField(max_length=20, default="booked", db_index=True)
    note = models.CharField(max_length=500, blank=True, default="")
    cancel_reason = models.CharField(max_length=500, blank=True, default="")
    encounter = models.ForeignKey(
        "emr.Encounter",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="bed_bookings",
    )

    class Meta:
        constraints = [
            ExclusionConstraint(
                name="beds_booking_no_overlap",
                expressions=[
                    (Period("start", "end", RangeBoundary()), RangeOperators.OVERLAPS),
                    ("bed", RangeOperators.EQUAL),
                ],
                condition=Q(deleted=False, status="booked"),
            ),
            models.CheckConstraint(
                condition=Q(end__gt=F("start")), name="beds_booking_end_after_start"
            ),
        ]

    def __str__(self):
        return f"Bed booking {self.external_id}"


class BedStatusChange(EMRBaseModel):
    """Who took a bed out of use, or put it back, and why."""

    bed = models.ForeignKey(
        BED, on_delete=models.CASCADE, related_name="bed_status_changes"
    )
    status = models.CharField(max_length=20)
    reason = models.CharField(max_length=500, blank=True, default="")

    def __str__(self):
        return f"{self.bed_id}: {self.status}"


class BedDay(EMRBaseModel):
    """One charged day. The unique date is what stops a day being charged twice."""

    encounter = models.ForeignKey(
        "emr.Encounter", on_delete=models.PROTECT, related_name="bed_days"
    )
    date = models.DateField()
    bed = models.ForeignKey(BED, on_delete=models.PROTECT, related_name="+")
    category = models.ForeignKey(BedCategory, on_delete=models.PROTECT)
    charge_item = models.ForeignKey(
        "emr.ChargeItem", on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["encounter", "date"], name="beds_one_charge_a_day"
            )
        ]

    def __str__(self):
        return f"{self.encounter_id}: {self.date}"
