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


class FoodChoice(models.TextChoices):
    VEGETARIAN = "vegetarian"
    NON_VEGETARIAN = "non_vegetarian"
    EGG = "egg"
    JAIN = "jain"


class DietType(EMRBaseModel):
    """A diet the hospital's kitchen can make, such as Soft or Low salt."""

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    name = models.CharField(max_length=60)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "name"],
                condition=Q(deleted=False),
                name="kitchen_diet_name_once",
            )
        ]

    def __str__(self):
        return self.name


class MealTime(EMRBaseModel):
    """Such as Lunch at 1:00 PM. A cut-off later than that is the evening before."""

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    name = models.CharField(max_length=40)
    serve_time = models.TimeField()
    cutoff_time = models.TimeField()
    # One extra meal for a visitor. Without it, extra meals are not charged.
    visitor_price = models.ForeignKey(
        "emr.ChargeItemDefinition",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["facility", "name"],
                condition=Q(deleted=False),
                name="kitchen_meal_name_once",
            )
        ]

    def __str__(self):
        return self.name


class DietOrder(EMRBaseModel):
    """What a patient should eat. Never changed: a new order replaces it.

    The order in force at a moment is the newest one that has started by then.
    """

    encounter = models.ForeignKey(
        "emr.Encounter", on_delete=models.PROTECT, related_name="kitchen_diet_orders"
    )
    diet = models.ForeignKey(DietType, on_delete=models.PROTECT, related_name="+")
    # Copied, so renaming a diet does not rewrite old orders.
    diet_name = models.CharField(max_length=60)
    choice = models.CharField(max_length=20, choices=FoodChoice)
    avoid = models.CharField(max_length=300, blank=True, default="")
    instructions = models.CharField(max_length=500, blank=True, default="")
    start = models.DateTimeField()

    def __str__(self):
        return f"diet order {self.external_id}"


class NothingByMouth(EMRBaseModel):
    """No food or drink from `start` until just before `end`. Then the diet resumes."""

    encounter = models.ForeignKey(
        "emr.Encounter", on_delete=models.PROTECT, related_name="kitchen_holds"
    )
    start = models.DateTimeField()
    end = models.DateTimeField(null=True, blank=True)
    # For doctors and nurses. It can say what is wrong, so the kitchen never gets it.
    reason = models.CharField(max_length=500, blank=True, default="")
    # Cancelled before it began.
    withdrawn = models.BooleanField(default=False)

    class Meta:
        constraints = [
            ExclusionConstraint(
                name="kitchen_one_hold_at_a_time",
                expressions=[
                    (Period("start", "end", RangeBoundary()), RangeOperators.OVERLAPS),
                    ("encounter", RangeOperators.EQUAL),
                ],
                condition=Q(deleted=False, withdrawn=False),
            ),
            models.CheckConstraint(
                condition=Q(end__isnull=True) | Q(end__gt=F("start")),
                name="kitchen_hold_end_after_start",
            ),
        ]

    def __str__(self):
        return f"nothing by mouth {self.external_id}"


class Tray(EMRBaseModel):
    """One patient's meal. It exists only once somebody has marked it."""

    TO_PREPARE, PREPARED = "to_prepare", "prepared"
    DELIVERED, NOT_EATEN = "delivered", "not_eaten"

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    encounter = models.ForeignKey(
        "emr.Encounter", on_delete=models.PROTECT, related_name="kitchen_trays"
    )
    meal = models.ForeignKey(MealTime, on_delete=models.PROTECT, related_name="+")
    day = models.DateField()
    status = models.CharField(max_length=20)
    # What was on the tray and where it was going when it was prepared.
    plate = models.JSONField(default=dict)
    place = models.JSONField(default=dict)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["encounter", "day", "meal"],
                condition=Q(deleted=False),
                name="kitchen_one_tray_a_meal",
            )
        ]
        indexes = [models.Index(fields=["facility", "day"], name="kitchen_tray_day")]

    def __str__(self):
        return f"tray {self.external_id}"


class TrayStep(EMRBaseModel):
    """Who marked a tray, and when. The person is `created_by`."""

    tray = models.ForeignKey(Tray, on_delete=models.CASCADE, related_name="steps")
    status = models.CharField(max_length=20)
    reason = models.CharField(max_length=300, blank=True, default="")

    def __str__(self):
        return f"{self.tray_id}: {self.status}"


class ExtraMeal(EMRBaseModel):
    """A meal for a visitor. The patient is charged when it is delivered."""

    ORDERED, DELIVERED, CANCELLED = "ordered", "delivered", "cancelled"

    facility = models.ForeignKey("facility.Facility", on_delete=models.PROTECT)
    encounter = models.ForeignKey(
        "emr.Encounter", on_delete=models.PROTECT, related_name="kitchen_extra_meals"
    )
    meal = models.ForeignKey(MealTime, on_delete=models.PROTECT, related_name="+")
    day = models.DateField()
    quantity = models.PositiveSmallIntegerField(default=1)
    choice = models.CharField(max_length=20, choices=FoodChoice)
    note = models.CharField(max_length=200, blank=True, default="")
    status = models.CharField(max_length=20, default=ORDERED)
    delivered_at = models.DateTimeField(null=True, blank=True)
    delivered_by = models.ForeignKey(
        "users.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    cancel_reason = models.CharField(max_length=300, blank=True, default="")
    charge_item = models.ForeignKey(
        "emr.ChargeItem",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        indexes = [models.Index(fields=["facility", "day"], name="kitchen_extra_day")]

    def __str__(self):
        return f"extra meal {self.external_id}"
