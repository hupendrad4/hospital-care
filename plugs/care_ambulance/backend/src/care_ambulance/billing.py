"""What a trip costs, and putting it on the patient's bill.

The price list item is the base price, with its own tax and discounts. Kilometres over
those included are added as a surcharge, so one charge item holds the whole trip.
"""

from copy import copy
from decimal import Decimal

from care.emr.models import Account
from care.emr.models.resource_category import merge_monetary_components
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
from django.utils.timezone import localtime
from rest_framework.exceptions import ValidationError

from care_ambulance.errors import Conflict
from care_ambulance.models import FINISHED, TripPrice, VehicleKind

# Billing cannot be done on these. A discharged patient can still be billed.
WRONG_VISIT = ("cancelled", "entered_in_error")


def rupees(amount):
    return f"₹{Decimal(amount):,.2f}".removesuffix(".00")


def components_of(definition):
    if not definition.category:
        return list(definition.price_components)
    return merge_monetary_components(
        definition.category.calculated_monetary_components,
        definition.price_components,
    )


def base_price(definition):
    """Before tax and discount, as in the price list."""
    for component in components_of(definition):
        if component.get("monetary_component_type") == "base":
            return Decimal(str(component["amount"]))
    return None


def has_tax(definition):
    return any(
        c.get("monetary_component_type") == "tax" for c in components_of(definition)
    )


def km_of(trip):
    if trip.odometer_end is None or trip.odometer_start is None:
        return None
    return trip.odometer_end - trip.odometer_start


def fix_price(trip):
    """Copy today's price onto the trip. False if the hospital has not set one."""
    price = (
        TripPrice.objects.filter(facility=trip.facility, kind=trip.vehicle.kind)
        .select_related("charge_definition__category", "charge_definition__facility")
        .first()
    )
    definition = price and price.charge_definition
    if (
        not definition
        or definition.status != "active"
        or base_price(definition) is None
    ):
        return False
    trip.charge_definition = definition
    trip.price_components = components_of(definition)
    trip.included_km, trip.per_km = price.included_km, price.per_km
    trip.amount = quote(trip)
    return True


def recalculate(trip):
    """After the distance or the patient changed. Keeps the price the trip had."""
    if trip.price_components:
        trip.amount = quote(trip)
    else:
        fix_price(trip)


def extra_km(trip):
    return max(km_of(trip) - trip.included_km, 0)


def price_note(trip):
    base = next(
        (
            c["amount"]
            for c in trip.price_components
            if c.get("monetary_component_type") == "base"
        ),
        None,
    )
    if base is None:
        return ""
    text = f"{rupees(base)} for up to {trip.included_km} km"
    if trip.per_km and (extra := extra_km(trip)):
        text += f", then {extra} km at {rupees(trip.per_km)}"
    return text


def build(trip, account=None):
    """The charge item for a trip, not saved."""
    definition = copy(trip.charge_definition)
    definition.category = None
    components = [
        # Some discounts depend on the patient, so without one they do not apply.
        component
        for component in trip.price_components
        if trip.patient or not component.get("conditions")
    ]
    if over := extra_km(trip) * trip.per_km:
        components.append({"monetary_component_type": "surcharge", "amount": str(over)})
    definition.price_components = components
    item = apply_charge_item_definition(
        definition,
        trip.patient,
        trip.facility,
        encounter=trip.encounter,
        account=account,
    )
    kind = VehicleKind(trip.vehicle.kind).label
    item.description = (
        f"{kind} {trip.vehicle.registration}, {km_of(trip)} km, "
        f"{localtime(trip.left_at):%-d %b %Y}. {price_note(trip)}"
    )
    return item


def quote(trip):
    # Without an account CARE would create one, and asking a price must save nothing.
    return build(trip, Account()).total_price.quantize(Decimal("0.01"))


def is_charged(trip):
    return bool(
        trip.charge_item and trip.charge_item.status not in CHARGE_ITEM_CANCELLED_STATUS
    )


def add_to_bill(trip, shown, user):
    """Needs the trip row locked: that is what stops a second charge."""
    if trip.status != FINISHED:
        raise Conflict("Only a finished trip can go on the bill")
    if is_charged(trip):
        raise Conflict("This trip is already on the bill")
    if not trip.encounter:
        raise ValidationError("Link the trip to a visit first")
    if trip.encounter.status in WRONG_VISIT:
        raise Conflict("This visit was cancelled. Link the trip to another visit")
    if not trip.price_components and not fix_price(trip):
        raise ValidationError("No price is set for this kind of vehicle")
    trip.amount = quote(trip)
    if trip.amount != shown:
        msg = f"The amount is now {rupees(trip.amount)}. Check it and try again"
        raise Conflict(msg)
    item = build(trip)
    item.created_by = item.updated_by = user
    item.save()
    trip.charge_item = item
    trip.updated_by = user
    trip.save()


def take_off_bill(trip, user):
    """Cancel the charge. Refused once it is on a final bill."""
    if not is_charged(trip):
        return False
    item = trip.charge_item
    try:
        handle_charge_item_cancel(item)
    except ValidationError as error:
        raise Conflict(
            "This trip is already on a final bill. Ask billing to cancel that bill first"
        ) from error
    except ObjectLocked as error:
        raise Conflict("Someone is working on this bill. Please try again") from error
    item.status = ChargeItemStatusOptions.aborted.value
    item.updated_by = user
    item.save()
    return True
