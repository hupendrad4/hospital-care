from care.emr.models import EMRBaseModel
from django.db import models
from django.db.models import F, Q

from care_bloodbank.constants import (
    COMPONENTS,
    CROSSMATCH_HOURS,
    GROUPS,
    RETURN_MINUTES,
)

ALIVE = Q(deleted=False)
GROUP_CHOICES = [(group, group) for group in GROUPS]
COMPONENT_CHOICES = list(COMPONENTS.items())


def by(**kwargs):
    """Who did a step. A person who did one cannot be deleted from the record."""
    return models.ForeignKey(
        "users.User", on_delete=models.PROTECT, related_name="+", **kwargs
    )


def by_later():
    return by(null=True, blank=True)


class Setup(EMRBaseModel):
    """One per hospital. Every step that changes blood locks this row first."""

    facility = models.OneToOneField("facility.Facility", on_delete=models.PROTECT)
    # Empty means this hospital does not collect blood itself.
    licence = models.CharField(max_length=100, blank=True, default="")
    crossmatch_hours = models.PositiveSmallIntegerField(default=CROSSMATCH_HOURS)
    return_minutes = models.PositiveSmallIntegerField(default=RETURN_MINUTES)
    expiring_days = models.PositiveSmallIntegerField(default=7)
    strict_platelets = models.BooleanField(default=True)
    # {key: name}, on top of the tests the law asks for.
    extra_tests = models.JSONField(default=dict)
    # {component: {group: fewest bags}}
    low_levels = models.JSONField(default=dict)

    def __str__(self):
        return f"blood bank {self.facility_id}"


class Price(EMRBaseModel):
    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    component = models.CharField(max_length=20, choices=COMPONENT_CHOICES)
    definition = models.ForeignKey(
        "emr.ChargeItemDefinition", on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "component"],
                condition=ALIVE,
                name="blood_one_price_per_component",
            )
        ]

    def __str__(self):
        return self.component


class Donor(EMRBaseModel):
    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    name = models.CharField(max_length=200)
    phone = models.CharField(max_length=20)
    sex = models.CharField(max_length=10)
    group = models.CharField(
        max_length=3, choices=GROUP_CHOICES, blank=True, default=""
    )
    last_donation = models.DateField(null=True, blank=True)
    deferred = models.BooleanField(default=False)
    # No date with deferred=True means for good.
    deferred_until = models.DateField(null=True, blank=True)
    deferral_reason = models.CharField(max_length=500, blank=True, default="")

    def __str__(self):
        return f"donor {self.external_id}"


class Donation(EMRBaseModel):
    """Blood given once by one person. Its tests and group count for all its bags."""

    CENTRE, OWN = "centre", "own"

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    number = models.CharField(max_length=40)
    source = models.CharField(max_length=10)
    source_name = models.CharField(max_length=200, blank=True, default="")
    licence = models.CharField(max_length=100)
    reference = models.CharField(max_length=200, blank=True, default="")
    donor = models.ForeignKey(
        Donor,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="donations",
    )
    collected_at = models.DateTimeField()
    group = models.CharField(max_length=3, choices=GROUP_CHOICES)
    reactive = models.BooleanField(default=False)
    entered_by = by()
    released_at = models.DateTimeField(null=True, blank=True)
    released_by = by_later()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "source_name", "number"],
                condition=ALIVE,
                name="blood_donation_number_once",
            ),
            models.CheckConstraint(
                condition=Q(released_by__isnull=True) | ~Q(released_by=F("entered_by")),
                name="blood_release_by_second_person",
            ),
            models.CheckConstraint(
                condition=Q(group__in=GROUPS), name="blood_donation_group_known"
            ),
        ]

    def __str__(self):
        return self.number


class ScreeningTest(EMRBaseModel):
    """Never changed or removed: a reactive result cannot be taken back."""

    donation = models.ForeignKey(
        Donation, on_delete=models.PROTECT, related_name="tests"
    )
    test = models.CharField(max_length=60)
    reactive = models.BooleanField()
    # Read from the blood centre's label, or tested in this hospital.
    from_label = models.BooleanField()
    method = models.CharField(max_length=200, blank=True, default="")
    tested_by = by()

    def __str__(self):
        return self.test


class BloodRequest(EMRBaseModel):
    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    encounter = models.ForeignKey(
        "emr.Encounter", on_delete=models.PROTECT, related_name="+"
    )
    patient = models.ForeignKey(
        "emr.Patient", on_delete=models.PROTECT, related_name="+"
    )
    component = models.CharField(max_length=20, choices=COMPONENT_CHOICES)
    units = models.PositiveSmallIntegerField()
    urgency = models.CharField(max_length=20)
    needed_by = models.DateTimeField()
    reason = models.CharField(max_length=1000)
    # The patient or family agreed, or why they could not be asked.
    consent = models.BooleanField()
    consent_note = models.CharField(max_length=500, blank=True, default="")
    doctor = by()
    requested_by = by()
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=1000, blank=True, default="")

    def __str__(self):
        return f"request {self.external_id}"


class Unit(EMRBaseModel):
    """One bag. Only `bank.move` changes its status."""

    QUARANTINE, AVAILABLE, RESERVED = "quarantine", "available", "reserved"
    ISSUED, TRANSFUSED = "issued", "transfused"
    RETURNED, DISCARDED = "returned", "discarded"

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    donation = models.ForeignKey(
        Donation, on_delete=models.PROTECT, related_name="units"
    )
    bag_number = models.CharField(max_length=40)
    component = models.CharField(max_length=20, choices=COMPONENT_CHOICES)
    # A copy of the donation's group, written only together with it.
    group = models.CharField(max_length=3, choices=GROUP_CHOICES)
    volume_ml = models.PositiveSmallIntegerField()
    expires_at = models.DateTimeField(db_index=True)
    storage = models.CharField(max_length=100, blank=True, default="")
    status = models.CharField(max_length=20, default=QUARANTINE, db_index=True)
    reserved_for = models.ForeignKey(
        BloodRequest,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reserved",
    )
    discard_reason = models.CharField(max_length=1000, blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "bag_number"],
                condition=ALIVE,
                name="blood_bag_number_once",
            ),
            models.CheckConstraint(
                condition=Q(status="reserved", reserved_for__isnull=False)
                | (~Q(status="reserved") & Q(reserved_for__isnull=True)),
                name="blood_reserved_for_someone",
            ),
            models.CheckConstraint(
                condition=~Q(status="discarded") | ~Q(discard_reason=""),
                name="blood_discard_has_reason",
            ),
        ]

    def __str__(self):
        return self.bag_number


class Voidable(EMRBaseModel):
    """A lab result entered wrongly is crossed out by a second person, never erased."""

    voided_at = models.DateTimeField(null=True, blank=True)
    voided_by = by_later()
    void_reason = models.CharField(max_length=1000, blank=True, default="")

    class Meta:
        abstract = True


class Sample(EMRBaseModel):
    """One tube of the patient's blood."""

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    patient = models.ForeignKey(
        "emr.Patient", on_delete=models.PROTECT, related_name="+"
    )
    encounter = models.ForeignKey(
        "emr.Encounter", on_delete=models.PROTECT, related_name="+"
    )
    number = models.CharField(max_length=40)
    collected_at = models.DateTimeField()
    collected_by = by()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "number"],
                condition=ALIVE,
                name="blood_sample_number_once",
            )
        ]

    def __str__(self):
        return self.number


class GroupTest(Voidable):
    sample = models.ForeignKey(
        Sample, on_delete=models.PROTECT, related_name="group_tests"
    )
    group = models.CharField(max_length=3, choices=GROUP_CHOICES)
    tested_by = by()
    # Used when a second sample is not possible: someone else accepts this one.
    accepted_by = by_later()
    accept_reason = models.CharField(max_length=1000, blank=True, default="")

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(accepted_by__isnull=True)
                | (~Q(accepted_by=F("tested_by")) & ~Q(accept_reason="")),
                name="blood_group_accepted_by_second_person",
            )
        ]

    def __str__(self):
        return self.group


class CrossMatch(Voidable):
    unit = models.ForeignKey(
        Unit, on_delete=models.PROTECT, related_name="crossmatches"
    )
    sample = models.ForeignKey(
        Sample, on_delete=models.PROTECT, related_name="crossmatches"
    )
    compatible = models.BooleanField()
    method = models.CharField(max_length=200, blank=True, default="")
    valid_until = models.DateTimeField()
    tested_by = by()

    def __str__(self):
        return f"cross-match {self.external_id}"


class Issue(EMRBaseModel):
    """One bag given out for one patient, until it is used or comes back."""

    unit = models.ForeignKey(Unit, on_delete=models.PROTECT, related_name="issues")
    request = models.ForeignKey(
        BloodRequest, on_delete=models.PROTECT, related_name="issues"
    )
    crossmatch = models.ForeignKey(
        CrossMatch, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    issued_at = models.DateTimeField(db_index=True)
    issued_by = by()
    taken_by = models.CharField(max_length=200)
    red_cells_seen = models.BooleanField(default=False)
    warnings = models.JSONField(default=list)
    emergency = models.BooleanField(default=False)
    emergency_reason = models.CharField(max_length=1000, blank=True, default="")
    authorised_by = by_later()
    # What the doctor accepted, in words. Kept exactly as it was then.
    accepted = models.JSONField(default=list)
    rh_positive_accepted = models.BooleanField(default=False)
    started_at = models.DateTimeField(null=True, blank=True)
    started_by = by_later()
    ended_at = models.DateTimeField(null=True, blank=True)
    ended_by = by_later()
    given_ml = models.PositiveSmallIntegerField(null=True, blank=True)
    returned_at = models.DateTimeField(null=True, blank=True)
    returned_by = by_later()
    return_note = models.CharField(max_length=1000, blank=True, default="")
    charge_item = models.ForeignKey(
        "emr.ChargeItem",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    # Something billing staff must put right by hand.
    charge_problem = models.CharField(max_length=300, blank=True, default="")

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["unit"],
                condition=ALIVE & Q(returned_at__isnull=True),
                name="blood_unit_out_once",
            ),
            models.CheckConstraint(
                condition=Q(emergency=False)
                | (Q(authorised_by__isnull=False) & ~Q(emergency_reason="")),
                name="blood_emergency_has_doctor_and_reason",
            ),
        ]

    def __str__(self):
        return f"issue {self.external_id}"


class BedsideCheck(EMRBaseModel):
    issue = models.ForeignKey(Issue, on_delete=models.PROTECT, related_name="checks")
    checked_by = by()
    checked_at = models.DateTimeField()

    def __str__(self):
        return f"check {self.external_id}"


class Reaction(EMRBaseModel):
    issue = models.ForeignKey(Issue, on_delete=models.PROTECT, related_name="reactions")
    kind = models.CharField(max_length=30)
    noticed_at = models.DateTimeField()
    action_taken = models.CharField(max_length=2000)
    stopped = models.BooleanField()
    reported_by = by()

    def __str__(self):
        return self.kind


class Event(EMRBaseModel):
    """What happened to a donation, a bag or the settings. Only ever added to."""

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    donation = models.ForeignKey(
        Donation, on_delete=models.PROTECT, null=True, blank=True, related_name="events"
    )
    unit = models.ForeignKey(
        Unit, on_delete=models.PROTECT, null=True, blank=True, related_name="events"
    )
    request = models.ForeignKey(
        BloodRequest, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    action = models.CharField(max_length=40)
    note = models.CharField(max_length=2000, blank=True, default="")
    at = models.DateTimeField()
    # Empty only for sample data.
    who = by_later()

    def __str__(self):
        return self.action
