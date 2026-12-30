from care.emr.models import EMRBaseModel
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import (
    ArrayField,
    DateTimeRangeField,
    RangeBoundary,
    RangeOperators,
)
from django.db import models
from django.db.models import F, Func, Q

USER = "users.User"

REQUESTED, ASSIGNED, LEFT, REACHED = "requested", "assigned", "left", "reached"
PICKED_UP, ARRIVED, FINISHED = "picked_up", "arrived", "finished"
CANCELLED = "cancelled"
# In the order they happen. Each has a time on the trip, named <step>_at.
STEPS = (REQUESTED, ASSIGNED, LEFT, REACHED, PICKED_UP, ARRIVED, FINISHED)
# On the road. Such a trip has no end yet, however long it takes.
OUT = (LEFT, REACHED, PICKED_UP, ARRIVED)
# Holds a vehicle and its crew.
LIVE = (ASSIGNED, *OUT)
OPEN = (REQUESTED, *LIVE)


class Period(Func):
    function = "TSTZRANGE"
    output_field = DateTimeRangeField()


class VehicleKind(models.TextChoices):
    BASIC = "basic", "Basic ambulance"
    ADVANCED = "advanced", "Advanced ambulance"
    TRANSPORT = "transport", "Patient transport"
    HEARSE = "hearse", "Hearse"
    OTHER = "other", "Other vehicle"


class Vehicle(EMRBaseModel):
    AVAILABLE, SERVICING, OUT_OF_USE = "available", "servicing", "out_of_use"

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    registration = models.CharField(max_length=20)
    kind = models.CharField(max_length=20, choices=VehicleKind)
    # Set by people. Being on a trip is read from the trips, never stored here.
    state = models.CharField(max_length=20, default=AVAILABLE)
    state_reason = models.CharField(max_length=300, blank=True, default="")
    equipment = ArrayField(models.CharField(max_length=60), default=list, blank=True)
    # What was not there at the last check of the equipment.
    missing = ArrayField(models.CharField(max_length=60), default=list, blank=True)
    checked_at = models.DateTimeField(null=True, blank=True)
    checked_by = models.ForeignKey(
        USER, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    # The last day each is good for.
    insurance_until = models.DateField(null=True, blank=True)
    fitness_until = models.DateField(null=True, blank=True)
    pollution_until = models.DateField(null=True, blank=True)
    service_due = models.DateField(null=True, blank=True)
    odometer = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "registration"],
                condition=Q(deleted=False),
                name="ambulance_registration_once",
            )
        ]

    def __str__(self):
        return self.registration


class VehicleLog(EMRBaseModel):
    """Who changed a vehicle's state or reading, or checked its equipment."""

    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, related_name="logs")
    what = models.CharField(max_length=20)
    note = models.CharField(max_length=2000, blank=True, default="")

    def __str__(self):
        return f"{self.vehicle_id}: {self.what}"


class CrewMember(EMRBaseModel):
    """Someone from the hospital's staff who goes on trips."""

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    user = models.ForeignKey(
        USER, on_delete=models.PROTECT, related_name="ambulance_crew"
    )
    may_drive = models.BooleanField(default=False)
    licence_until = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "user"],
                condition=Q(deleted=False),
                name="ambulance_crew_member_once",
            ),
            models.CheckConstraint(
                condition=Q(may_drive=False) | Q(licence_until__isnull=False),
                name="ambulance_driver_has_licence_date",
            ),
        ]

    def __str__(self):
        return f"crew {self.external_id}"


class TripPrice(EMRBaseModel):
    """The price list item is the base price. It covers the first `included_km`."""

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    kind = models.CharField(max_length=20, choices=VehicleKind)
    charge_definition = models.ForeignKey(
        "emr.ChargeItemDefinition", on_delete=models.PROTECT, related_name="+"
    )
    included_km = models.PositiveIntegerField(default=0)
    per_km = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "kind"],
                condition=Q(deleted=False),
                name="ambulance_one_price_per_kind",
            )
        ]

    def __str__(self):
        return f"{self.facility_id}: {self.kind}"


class Trip(EMRBaseModel):
    """A call, and the trip made for it.

    Overlaps are stopped twice, here for the vehicle and in TripCrew for people:
    - planned times of live trips cannot overlap;
    - only one trip can be on the road at a time. This is what covers a trip that is
      still out after it should be back. Its real end is not known, and treating that
      as "forever" would block every booking for tomorrow.
    """

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    kind = models.CharField(max_length=20)
    urgency = models.CharField(max_length=20)
    status = models.CharField(max_length=20, default=REQUESTED, db_index=True)
    # Kept even with no patient record: people phone before they are registered.
    caller_name = models.CharField(max_length=200)
    caller_phone = models.CharField(max_length=20)
    patient_name = models.CharField(max_length=200, blank=True, default="")
    pickup = models.CharField(max_length=500)
    drop = models.CharField(max_length=500)
    reason = models.CharField(max_length=500, blank=True, default="")
    ahead = models.BooleanField(default=False)
    wanted_at = models.DateTimeField(db_index=True)
    patient = models.ForeignKey(
        "emr.Patient",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ambulance_trips",
    )
    encounter = models.ForeignKey(
        "emr.Encounter",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ambulance_trips",
    )

    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="trips",
    )
    # Planned. Set when a vehicle is assigned.
    start = models.DateTimeField(null=True, blank=True)
    until = models.DateTimeField(null=True, blank=True)
    expired_reason = models.CharField(max_length=500, blank=True, default="")

    requested_at = models.DateTimeField()
    assigned_at = models.DateTimeField(null=True, blank=True)
    left_at = models.DateTimeField(null=True, blank=True)
    reached_at = models.DateTimeField(null=True, blank=True)
    picked_up_at = models.DateTimeField(null=True, blank=True)
    arrived_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=500, blank=True, default="")

    odometer_start = models.PositiveIntegerField(null=True, blank=True)
    odometer_end = models.PositiveIntegerField(null=True, blank=True)

    # Copied when the trip finishes, so a new price does not change old trips.
    charge_definition = models.ForeignKey(
        "emr.ChargeItemDefinition",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    price_components = models.JSONField(default=list, blank=True)
    included_km = models.PositiveIntegerField(default=0)
    per_km = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    charge_item = models.OneToOneField(
        "emr.ChargeItem",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="ambulance_trip",
    )

    class Meta:
        constraints = [
            ExclusionConstraint(
                name="ambulance_vehicle_plan_overlap",
                expressions=[
                    (
                        Period("start", "until", RangeBoundary()),
                        RangeOperators.OVERLAPS,
                    ),
                    ("vehicle", RangeOperators.EQUAL),
                ],
                condition=Q(deleted=False, status__in=LIVE),
            ),
            models.UniqueConstraint(
                fields=["vehicle"],
                condition=Q(deleted=False, status__in=OUT),
                name="ambulance_vehicle_out_once",
            ),
            models.CheckConstraint(
                condition=~Q(status__in=LIVE)
                | Q(
                    vehicle__isnull=False,
                    start__isnull=False,
                    until__isnull=False,
                    until__gt=F("start"),
                ),
                name="ambulance_live_trip_is_planned",
            ),
            models.CheckConstraint(
                condition=Q(odometer_end__isnull=True)
                | Q(
                    odometer_start__isnull=False,
                    odometer_end__gte=F("odometer_start"),
                ),
                name="ambulance_odometer_not_backwards",
            ),
        ]

    def __str__(self):
        return f"trip {self.external_id}"


class TripCrew(EMRBaseModel):
    """One person on one trip. A row each, so that a driver of one trip cannot be
    the helper on another. The last four are copies from the trip, made only by
    `trips.keep_crew_in_step`, because a constraint cannot look at another table."""

    DRIVER, HELPER = "driver", "helper"

    trip = models.ForeignKey(Trip, on_delete=models.PROTECT, related_name="crew")
    user = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    job = models.CharField(max_length=10)
    start = models.DateTimeField()
    until = models.DateTimeField()
    live = models.BooleanField(default=True)
    out = models.BooleanField(default=False)

    class Meta:
        constraints = [
            ExclusionConstraint(
                name="ambulance_person_plan_overlap",
                expressions=[
                    (
                        Period("start", "until", RangeBoundary()),
                        RangeOperators.OVERLAPS,
                    ),
                    ("user", RangeOperators.EQUAL),
                ],
                condition=Q(deleted=False, live=True),
            ),
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(deleted=False, out=True),
                name="ambulance_person_out_once",
            ),
            models.UniqueConstraint(
                fields=["trip", "job"],
                condition=Q(deleted=False),
                name="ambulance_one_person_per_job",
            ),
        ]

    def __str__(self):
        return f"{self.trip_id}: {self.job}"


class TripEvent(EMRBaseModel):
    """Who did what on a trip, and when."""

    trip = models.ForeignKey(Trip, on_delete=models.PROTECT, related_name="events")
    what = models.CharField(max_length=20)
    note = models.CharField(max_length=1000, blank=True, default="")

    def __str__(self):
        return f"{self.trip_id}: {self.what}"
