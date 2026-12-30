from care.emr.models import EMRBaseModel
from django.db import models


class StockLevel(EMRBaseModel):
    """At or below this quantity an item is low. All batches of it count together."""

    product_knowledge = models.ForeignKey(
        "emr.ProductKnowledge", on_delete=models.PROTECT, related_name="+"
    )
    location = models.ForeignKey(
        "emr.FacilityLocation", on_delete=models.PROTECT, related_name="+"
    )
    minimum = models.DecimalField(max_digits=20, decimal_places=6)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["product_knowledge", "location"],
                name="reports_one_level_per_item_and_place",
            )
        ]

    def __str__(self):
        return f"stock level {self.external_id}"
