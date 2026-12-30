from care.emr.models import EMRBaseModel
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import (
    DateTimeRangeField,
    RangeBoundary,
    RangeOperators,
)
from django.db import models
from django.db.models import F, Func, Q


class Period(Func):
    function = "TSTZRANGE"
    output_field = DateTimeRangeField()


class ShiftType(EMRBaseModel):
    """Such as Morning, 7:00 to 14:00. An end not after the start is the next day."""

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    name = models.CharField(max_length=40)
    start_time = models.TimeField()
    end_time = models.TimeField()
    color = models.CharField(max_length=20, default="blue")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "name"],
                condition=Q(deleted=False),
                name="shifts_type_name_once",
            )
        ]

    def __str__(self):
        return self.name


class Duty(EMRBaseModel):
    """One person working one shift. `day` is the day it starts."""

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    user = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="duties"
    )
    shift = models.ForeignKey(ShiftType, on_delete=models.PROTECT, related_name="+")
    # Reception, billing and similar staff may work in no particular ward.
    location = models.ForeignKey(
        "emr.FacilityLocation",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    day = models.DateField(db_index=True)
    # Copied from the shift, so changing its times later does not rewrite the past.
    start = models.DateTimeField()
    end = models.DateTimeField()
    # Only people who plan the roster see a duty before it is published.
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            ExclusionConstraint(
                name="shifts_person_in_one_place",
                expressions=[
                    (Period("start", "end", RangeBoundary()), RangeOperators.OVERLAPS),
                    ("user", RangeOperators.EQUAL),
                ],
                condition=Q(deleted=False),
            ),
            models.CheckConstraint(
                condition=Q(end__gt=F("start")), name="shifts_end_after_start"
            ),
        ]

    def __str__(self):
        return f"duty {self.external_id}"


class Leave(EMRBaseModel):
    REQUESTED, APPROVED = "requested", "approved"
    REFUSED, CANCELLED = "refused", "cancelled"

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    user = models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="leaves"
    )
    first = models.DateField()
    last = models.DateField()
    kind = models.CharField(max_length=20)
    reason = models.CharField(max_length=500, blank=True, default="")
    status = models.CharField(max_length=20, default=REQUESTED, db_index=True)
    decided_by = models.ForeignKey(
        "users.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(last__gte=F("first")), name="shifts_leave_in_order"
            )
        ]

    def __str__(self):
        return f"leave {self.external_id}"


class StaffingNeed(EMRBaseModel):
    """The fewest people a ward should have in a shift. All jobs count together."""

    location = models.ForeignKey(
        "emr.FacilityLocation", on_delete=models.PROTECT, related_name="+"
    )
    shift = models.ForeignKey(ShiftType, on_delete=models.PROTECT, related_name="+")
    minimum = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["location", "shift"],
                condition=Q(deleted=False),
                name="shifts_one_need_per_ward_and_shift",
            )
        ]

    def __str__(self):
        return f"need {self.external_id}"
