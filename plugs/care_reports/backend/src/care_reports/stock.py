from datetime import timedelta
from decimal import Decimal

from care.emr.models.inventory_item import InventoryItem
from django.utils.timezone import localdate

from care_reports.models import StockLevel

SOON = timedelta(days=90)


def plain(quantity):
    return f"{quantity.normalize():f}"


def stock(facility):
    """Each item in each store, all batches together. Expired stock does not count."""
    today = localdate()
    levels = {
        (level.product_knowledge_id, level.location_id): level.minimum
        for level in StockLevel.objects.filter(location__facility=facility)
    }
    items, batches = {}, []
    for row in (
        InventoryItem.objects.filter(
            location__facility=facility,
            location__status="active",
            status="active",
            product__status="active",
        )
        .select_related("location", "product__product_knowledge")
        .order_by("product__product_knowledge__name", "location__name")
    ):
        product, place = row.product, row.location
        knowledge = product.product_knowledge
        key = (knowledge.pk, place.pk)
        item = items.setdefault(
            key,
            {
                "product": str(knowledge.external_id),
                "name": knowledge.name,
                "location": {"id": str(place.external_id), "name": place.name},
                "quantity": Decimal(0),
                "minimum": levels.get(key),
            },
        )
        expiry = product.expiration_date and localdate(product.expiration_date)
        expired = bool(expiry and expiry < today)
        if not expired:
            item["quantity"] += row.net_content
        if expiry and row.net_content > 0 and expiry <= today + SOON:
            batches.append(
                {
                    "name": knowledge.name,
                    "location": place.name,
                    "lot_number": (product.batch or {}).get("lot_number") or "",
                    "quantity": plain(row.net_content),
                    "expiry_date": expiry,
                    "expired": expired,
                }
            )

    def describe(item):
        quantity, minimum = item["quantity"], item["minimum"]
        state = "enough"
        if quantity <= 0:
            state = "none"
        elif minimum is not None and quantity <= minimum:
            state = "low"
        return {
            **item,
            "quantity": plain(quantity),
            "minimum": None if minimum is None else plain(minimum),
            "state": state,
        }

    return {
        "items": [describe(item) for item in items.values()],
        "expiring": sorted(batches, key=lambda batch: batch["expiry_date"]),
    }
