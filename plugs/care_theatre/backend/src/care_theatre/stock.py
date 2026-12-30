"""Surgery items taken from the hospital's stock.

CARE works out how much stock is left from deliveries and dispenses, so an item used in
surgery is saved as a dispense. That lowers the stock and adds the charge, exactly as the
pharmacy does. Call these with the case row locked, in a transaction.
"""

from contextlib import contextmanager

from care.emr.locks.billing import InventoryItemLock
from care.emr.models.inventory_item import InventoryItem
from care.emr.models.medication_dispense import MedicationDispense
from care.emr.resources.charge_item.apply_charge_item_definition import (
    apply_charge_item_definition,
)
from care.emr.resources.charge_item.handle_charge_item_cancel import (
    handle_charge_item_cancel,
)
from care.emr.resources.charge_item.spec import (
    CHARGE_ITEM_CANCELLED_STATUS,
    ChargeItemResourceOptions,
    ChargeItemStatusOptions,
)
from care.emr.resources.inventory.inventory_item.sync_inventory_item import (
    sync_inventory_item,
)
from care.emr.resources.medication.dispense.spec import (
    MEDICATION_DISPENSE_CANCELLED_STATUSES,
    MedicationDispenseStatus,
)
from care.utils.lock import ObjectLocked
from care.utils.shortcuts import get_object_or_404
from care.utils.time_util import care_now
from rest_framework.exceptions import ValidationError

from care_theatre.constants import ItemKind
from care_theatre.services import Conflict
from care_theatre.specs import batch_of


@contextmanager
def locked(stock):
    """CARE does not wait for a busy record, so ask the user to press again."""
    try:
        with InventoryItemLock(stock):
            yield
    except ObjectLocked as exc:
        raise Conflict("Someone else is using this stock. Please try again") from exc


def usable_stock(facility):
    return InventoryItem.objects.filter(
        location__facility=facility,
        location__status="active",
        status="active",
        product__status="active",
    )


def take_stock(case, user, data):
    """Lower the stock and charge for it. Returns the fields of the surgery item."""
    stock = get_object_or_404(usable_stock(case.facility), external_id=data.stock)
    with locked(stock):
        # Someone may have used some since it was read above.
        stock.refresh_from_db()
        if stock.net_content < data.quantity:
            left = f"{stock.net_content.normalize():f}"
            msg = f"Not enough stock: only {left} left"
            raise Conflict(msg)
        product = stock.product
        batch = batch_of(product)
        lot_number = batch["lot_number"] or data.lot_number
        if data.kind == ItemKind.implant and not (lot_number or data.serial_number):
            raise ValidationError("An implant needs a lot number or a serial number")
        now = care_now()
        dispense = MedicationDispense.objects.create(
            status=MedicationDispenseStatus.completed.value,
            category="inpatient",
            when_prepared=now,
            when_handed_over=now,
            note=f"Used in surgery: {case.procedure_name}",
            encounter=case.encounter,
            patient=case.patient,
            location=stock.location,
            item=stock,
            quantity=data.quantity,
            created_by=user,
            updated_by=user,
        )
        if product.charge_item_definition:
            charge = apply_charge_item_definition(
                product.charge_item_definition,
                case.patient,
                case.facility,
                encounter=case.encounter,
                quantity=data.quantity,
            )
            charge.service_resource = (
                ChargeItemResourceOptions.medication_dispense.value
            )
            charge.service_resource_id = str(dispense.external_id)
            charge.performer_actor = case.surgeon
            charge.created_by = charge.updated_by = user
            charge.save()
            dispense.charge_item = charge
            dispense.save(update_fields=["charge_item", "modified_date"])
        sync_inventory_item(inventory_item=stock)
    return {
        "dispense": dispense,
        "name": product.product_knowledge.name,
        "lot_number": lot_number,
        "expiry_date": batch["expiry_date"] or data.expiry_date,
    }


def return_stock(dispense, user):
    """Undo take_stock. Refused once the item is on a final bill."""
    with locked(dispense.item):
        dispense.refresh_from_db()
        if dispense.status in MEDICATION_DISPENSE_CANCELLED_STATUSES:
            return
        charge = dispense.charge_item
        if charge and charge.status not in CHARGE_ITEM_CANCELLED_STATUS:
            try:
                handle_charge_item_cancel(charge)
            except ValidationError as exc:
                raise Conflict(
                    "This item is already on a final bill. "
                    "Ask billing to cancel that bill first"
                ) from exc
            charge.status = ChargeItemStatusOptions.aborted.value
            charge.updated_by = user
            charge.save()
        dispense.status = MedicationDispenseStatus.entered_in_error.value
        dispense.updated_by = user
        dispense.save(update_fields=["status", "updated_by", "modified_date"])
        sync_inventory_item(inventory_item=dispense.item)
