"""Extra meals on the patient's bill.

The charge is made on delivery. So a meal nobody received, for example because the
patient went home first, never reaches the bill.
"""

from care.emr.resources.charge_item.apply_charge_item_definition import (
    apply_charge_item_definition,
)
from care.emr.resources.charge_item.handle_charge_item_cancel import (
    handle_charge_item_cancel,
)
from care.emr.resources.charge_item.spec import (
    CHARGE_ITEM_CANCELLED_STATUS,
    ChargeItemStatusOptions,
)
from care.utils.lock import ObjectLocked
from rest_framework.exceptions import ValidationError

from care_kitchen.kitchen import Conflict


def charge(extra, by):
    """The charge for this extra meal, or None if the hospital set no price."""
    definition = extra.meal.visitor_price
    if not definition or definition.status != "active":
        return None
    item = apply_charge_item_definition(
        definition,
        extra.encounter.patient,
        extra.facility,
        encounter=extra.encounter,
        quantity=extra.quantity,
    )
    item.description = f"Visitor meal: {extra.meal.name}, {extra.day:%d %b %Y}"
    item.created_by = item.updated_by = by
    item.save()
    return item


def cancel_charge(item, by):
    """Take the charge off the bill. Refused once it is on a final bill."""
    if not item:
        return
    try:
        # Also reads the charge again, as billing may have changed it.
        handle_charge_item_cancel(item)
    except ValidationError as error:
        raise Conflict(
            "This meal is already on a final bill. Ask billing to cancel that bill first"
        ) from error
    except ObjectLocked as error:
        raise Conflict("Someone is changing this bill. Please try again") from error
    if item.status in CHARGE_ITEM_CANCELLED_STATUS:
        return
    item.status = ChargeItemStatusOptions.aborted.value
    item.updated_by = by
    item.save()
