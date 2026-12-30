from care.emr.models.base import EMRBaseModel
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import (
    ArrayField,
    DateTimeRangeField,
    RangeBoundary,
    RangeOperators,
)
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Func, Q

from care_theatre.constants import BOOKED, IN_ROOM

USER = "users.User"


class SlotRange(Func):
    function = "TSTZRANGE"
    output_field = DateTimeRangeField()


def _no_overlap(name, field):
    return ExclusionConstraint(
        name=name,
        expressions=[
            (
                SlotRange("scheduled_start", "scheduled_end", RangeBoundary()),
                RangeOperators.OVERLAPS,
            ),
            (field, RangeOperators.EQUAL),
        ],
        condition=Q(deleted=False, status__in=BOOKED),
    )


class TheatreRoom(EMRBaseModel):
    """Marks a CARE location as an operating theatre. Name and place stay there."""

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    location = models.OneToOneField(
        "emr.FacilityLocation", on_delete=models.PROTECT, related_name="theatre_room"
    )
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"Theatre room {self.external_id}"


class SurgeryCase(EMRBaseModel):
    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    patient = models.ForeignKey(
        "emr.Patient", on_delete=models.PROTECT, related_name="theatre_cases"
    )
    encounter = models.ForeignKey(
        "emr.Encounter", on_delete=models.PROTECT, related_name="theatre_cases"
    )
    status = models.CharField(max_length=20, default="requested", db_index=True)
    priority = models.CharField(max_length=20, default="elective")
    procedure_name = models.CharField(max_length=255)
    procedure_code = models.JSONField(null=True, blank=True)
    laterality = models.CharField(max_length=20)
    indication = models.TextField(default="", blank=True)
    surgeon = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    anaesthetist = models.ForeignKey(
        USER, on_delete=models.PROTECT, related_name="+", null=True, blank=True
    )
    # Same shape as Encounter.care_team: details in JSON, ids cached for queries.
    team = models.JSONField(default=list, blank=True)
    team_users = ArrayField(models.IntegerField(), default=list, blank=True)
    room = models.ForeignKey(
        TheatreRoom,
        on_delete=models.PROTECT,
        related_name="cases",
        null=True,
        blank=True,
    )
    scheduled_start = models.DateTimeField(null=True, blank=True, db_index=True)
    scheduled_end = models.DateTimeField(null=True, blank=True)
    anaesthesia_start = models.DateTimeField(null=True, blank=True)
    actual_start = models.DateTimeField(null=True, blank=True)
    actual_end = models.DateTimeField(null=True, blank=True)
    charge_item = models.OneToOneField(
        "emr.ChargeItem",
        on_delete=models.PROTECT,
        related_name="theatre_case",
        null=True,
        blank=True,
    )

    class Meta:
        constraints = [
            _no_overlap("theatre_room_no_overlap", "room"),
            # Deliberately not limited to one facility: a surgeon is one person.
            _no_overlap("theatre_surgeon_no_overlap", "surgeon"),
            models.UniqueConstraint(
                fields=["room"],
                condition=Q(deleted=False, status__in=IN_ROOM),
                name="theatre_one_case_in_room",
            ),
            models.CheckConstraint(
                condition=Q(scheduled_end__gt=F("scheduled_start")),
                name="theatre_slot_end_after_start",
            ),
            # Without this, a null range would overlap everything.
            models.CheckConstraint(
                condition=~Q(status__in=BOOKED)
                | Q(
                    room__isnull=False,
                    scheduled_start__isnull=False,
                    scheduled_end__isnull=False,
                ),
                name="theatre_booked_case_has_slot",
            ),
            models.CheckConstraint(
                condition=Q(actual_end__gte=F("actual_start")),
                name="theatre_actual_end_after_start",
            ),
        ]

    def __str__(self):
        return f"Surgery case {self.external_id}"


class CaseEvent(EMRBaseModel):
    """Append-only audit trail; created_by and created_date say who and when."""

    case = models.ForeignKey(
        SurgeryCase, on_delete=models.PROTECT, related_name="events"
    )
    action = models.CharField(max_length=40)
    from_status = models.CharField(max_length=20, default="", blank=True)
    to_status = models.CharField(max_length=20, default="", blank=True)
    reason = models.TextField(default="", blank=True)
    details = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return f"{self.action} {self.external_id}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Audit events cannot be changed")
        super().save(*args, **kwargs)

    def delete(self, *args):
        raise ValidationError("Audit events cannot be deleted")


class ChecklistSignoff(EMRBaseModel):
    case = models.ForeignKey(
        SurgeryCase, on_delete=models.PROTECT, related_name="signoffs"
    )
    stage = models.CharField(max_length=30)
    version = models.CharField(max_length=20)
    items = models.JSONField()  # wording and answer, as shown when signed
    signed_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    signed_at = models.DateTimeField()
    voided_by = models.ForeignKey(
        USER, on_delete=models.PROTECT, related_name="+", null=True, blank=True
    )
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.TextField(default="", blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["case", "stage"],
                condition=Q(deleted=False, voided_at__isnull=True),
                name="theatre_one_active_signoff",
            )
        ]

    def __str__(self):
        return f"{self.stage} {self.external_id}"


class TheatreNote(EMRBaseModel):
    case = models.ForeignKey(
        SurgeryCase, on_delete=models.PROTECT, related_name="notes"
    )
    kind = models.CharField(max_length=20)
    content = models.JSONField(default=dict)
    revision = models.PositiveIntegerField(default=1)
    signed_by = models.ForeignKey(
        USER, on_delete=models.PROTECT, related_name="+", null=True, blank=True
    )
    signed_at = models.DateTimeField(null=True, blank=True)
    amends = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="amendments",
        null=True,
        blank=True,
    )
    amendment_reason = models.TextField(default="", blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["case", "kind"],
                condition=Q(deleted=False, amends__isnull=True),
                name="theatre_one_primary_note",
            ),
            models.UniqueConstraint(
                fields=["amends"],
                condition=Q(deleted=False, signed_at__isnull=True),
                name="theatre_one_open_amendment",
            ),
        ]

    def __str__(self):
        return f"{self.kind} note {self.external_id}"

    def _refuse_if_signed(self):
        if (
            self.pk
            and type(self)
            ._base_manager.filter(pk=self.pk, signed_at__isnull=False)
            .exists()
        ):
            raise ValidationError("A signed note cannot be changed; amend it instead")

    def save(self, *args, **kwargs):
        self._refuse_if_signed()
        super().save(*args, **kwargs)

    def delete(self, *args):
        self._refuse_if_signed()
        super().delete(*args)


class CaseItem(EMRBaseModel):
    case = models.ForeignKey(
        SurgeryCase, on_delete=models.PROTECT, related_name="items"
    )
    kind = models.CharField(max_length=20)
    name = models.CharField(max_length=255)
    manufacturer = models.CharField(max_length=255, default="", blank=True)
    lot_number = models.CharField(max_length=100, default="", blank=True)
    serial_number = models.CharField(max_length=100, default="", blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    # Set when it came from the hospital's own stock: this is what lowers the stock.
    dispense = models.OneToOneField(
        "emr.MedicationDispense",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
    )
    voided_by = models.ForeignKey(
        USER, on_delete=models.PROTECT, related_name="+", null=True, blank=True
    )
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.TextField(default="", blank=True)

    def __str__(self):
        return f"{self.kind} {self.external_id}"
