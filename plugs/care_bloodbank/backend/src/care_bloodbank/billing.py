"""The price of a bag on the patient's bill. A billing problem never stops blood."""

import logging

from care.emr.models import ChargeItem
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
from django.db import transaction

from care_bloodbank.constants import COMPONENTS
from care_bloodbank.models import Price

logger = logging.getLogger(__name__)
FINAL = (ChargeItemStatusOptions.billed.value, ChargeItemStatusOptions.paid.value)


def add_charge(issue, user):
    unit, request = issue.unit, issue.request
    price = (
        Price.objects.filter(facility=unit.facility_id, component=unit.component)
        .select_related("definition")
        .first()
    )
    if not price:
        return
    try:
        with transaction.atomic():
            if price.definition.status != "active":
                msg = "The price is not in use"
                raise ValueError(msg)
            item = apply_charge_item_definition(
                price.definition,
                request.patient,
                request.facility,
                encounter=request.encounter,
                quantity=1,
            )
            item.description = f"{COMPONENTS[unit.component]}, bag {unit.bag_number}"
            item.created_by = item.updated_by = user
            item.save()
            issue.charge_item = item
            issue.save(update_fields=["charge_item", "modified_date"])
    except Exception:
        logger.exception("Blood charge failed for issue %s", issue.external_id)
        issue.charge_item = None
        issue.charge_problem = "The price could not be added to the bill"
        issue.save(update_fields=["charge_problem", "modified_date"])


def cancel_charge(issue, user):
    if not issue.charge_item_id:
        return
    try:
        with transaction.atomic():
            item = ChargeItem.objects.get(pk=issue.charge_item_id)
            if item.status in CHARGE_ITEM_CANCELLED_STATUS:
                return
            # An item on a draft bill is "billed" too; CARE's own step below takes it
            # off a draft and refuses a final one.
            if item.status in FINAL and not item.paid_invoice_id:
                msg = "Already billed"
                raise ValueError(msg)
            handle_charge_item_cancel(item)
            item.status = ChargeItemStatusOptions.aborted.value
            item.updated_by = user
            item.save()
    except Exception:
        logger.exception("Blood charge not cancelled for issue %s", issue.external_id)
        issue.charge_problem = (
            "The bag came back unused, but its price is still on the bill"
        )
        issue.save(update_fields=["charge_problem", "modified_date"])
