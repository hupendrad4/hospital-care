"""What the hospital sets up itself: its wards, its beds and the price of a day."""

import re
import uuid
from decimal import ROUND_HALF_UP, Decimal

from care.emr.api.viewsets.location import FacilityLocationViewSet
from care.emr.models import ChargeItemDefinition, FacilityLocation
from care.emr.models.resource_category import ResourceCategory
from care.utils.time_util import care_now
from django.conf import settings
from django.utils.text import slugify
from rest_framework.exceptions import ValidationError

from care_beds.beds import BOOKED, Conflict, lock_bed
from care_beds.models import BedBooking, BedCategory, LocationCategory

WARD = "wa"
# Where a ward can be: site, building, wing, level, area.
PLACES = ("si", "bu", "wi", "lvl", "area")


def with_price(components, price):
    """The same price parts with another base. Tax and discounts stay as they are."""
    base = {"monetary_component_type": "base", "amount": str(price), "conditions": []}
    # The accounts add-on can hide the GST inside a price. Then what is typed includes it.
    inside = sum(
        (
            Decimal(str(c.get("factor") or 0))
            for c in components
            if (c.get("code") or {}).get("code") == "gst-inside"
        ),
        Decimal(0),
    )
    if inside:
        amount = (price * 100 / (100 + inside)).quantize(
            Decimal("0.000001"), ROUND_HALF_UP
        )
        base["amount"] = format(amount.normalize(), "f")
    others = [c for c in components if c.get("monetary_component_type") != "base"]
    return [base, *others]


def bed_price_group(facility):
    """The price-list group the hospital already keeps its bed prices in."""
    used = (
        BedCategory.objects.filter(
            facility=facility, charge_definition__category__isnull=False
        )
        .order_by("pk")
        .values_list("charge_definition__category", flat=True)
        .first()
    )
    return ResourceCategory.objects.filter(pk=used).first() if used else None


def new_definition(category, components, like=None):
    slug = (
        f"bed-{slugify(category.name)[:30].strip('-') or 'day'}-{uuid.uuid4().hex[:6]}"
    )
    return ChargeItemDefinition(
        facility=category.facility,
        title=f"{category.name}, per day",
        slug=ChargeItemDefinition.calculate_slug_from_facility(
            category.facility.external_id, slug
        ),
        status="active",
        price_components=components,
        can_edit_charge_item=like.can_edit_charge_item if like else True,
        discount_configuration=like.discount_configuration if like else None,
        category=like.category if like else bed_price_group(category.facility),
    )


def set_day_price(category, price, user):
    """Write the typed amount into the price list, which every bill is made from.

    Two categories can point at one price. Then this one gets its own, so that
    changing Private does not quietly change Deluxe.
    """
    current = category.charge_definition
    components = with_price(current.price_components if current else [], price)
    shared = (
        current
        and BedCategory.objects.filter(charge_definition=current)
        .exclude(pk=category.pk)
        .exists()
    )
    if current and not shared:
        definition = ChargeItemDefinition.objects.select_for_update(of=("self",)).get(
            pk=current.pk
        )
        definition.price_components = with_price(definition.price_components, price)
        definition.version += 1
    else:
        definition = new_definition(category, components, like=current)
        definition.created_by = user
    definition.updated_by = user
    definition.save()
    category.charge_definition = definition


def locations(request, facility):
    """CARE's own screen for places, so its limits and permissions apply here too."""
    view = FacilityLocationViewSet()
    view.request = request
    view.kwargs = {"facility_external_id": str(facility.external_id)}
    view.action = "create"
    view.format_kwarg = None
    return view


def split_name(name):
    """GW-07 is GW-, 7 and two digits."""
    match = re.fullmatch(r"(.*?)(\d+)", name)
    return (match[1], int(match[2]), len(match[2])) if match else (name, 0, 0)


def next_names(ward, taken, count, prefix=None):
    """Go on from the ward's last bed: after GW-10 comes GW-11."""
    if not prefix:
        beds = [split_name(n) for n in taken[ward.pk]] if ward.pk in taken else []
        last = max((b for b in beds if b[2]), key=lambda b: b[1], default=None)
        words = re.findall(r"[^\W\d_]", "".join(w[0] for w in ward.name.split() if w))
        prefix = last[0] if last else f"{''.join(words).upper() or 'B'}-"
    used = {name.lower() for names in taken.values() for name in names}
    own = [
        (number, digits)
        for start, number, digits in map(split_name, taken.get(ward.pk, ()))
        if start == prefix and digits
    ]
    number, digits = max(own, default=(0, 2))
    names = []
    while len(names) < count:
        number += 1
        name = f"{prefix}{number:0{digits}d}"
        if name.lower() not in used:
            names.append(name)
    return names


def add_beds(request, facility, data, category):
    """Make the ward if it is new, then its beds. All or nothing."""
    view = locations(request, facility)
    if data.ward:
        ward = FacilityLocation.objects.select_for_update(of=("self",)).filter(
            external_id=data.ward, facility=facility, mode="kind", status="active"
        )
        ward = ward.first()
        if not ward:
            raise ValidationError("Choose a ward")
    else:
        made = view.handle_create(
            {
                "name": data.ward_name,
                "description": "",
                "status": "active",
                "operational_status": "U",
                "form": WARD,
                "mode": "kind",
                "parent": str(data.inside) if data.inside else None,
                "organizations": [str(o) for o in data.departments],
            }
        )
        ward = FacilityLocation.objects.get(external_id=made["id"])
        if category:
            LocationCategory.objects.create(
                location=ward, category=category, updated_by=request.user
            )
    room = settings.MAX_LOCATION_IN_FACILITY - (
        FacilityLocation.objects.filter(facility=facility).count()
    )
    if data.count > room:
        message = f"This hospital can add at most {max(room, 0)} more"
        raise ValidationError(message)
    taken = {}
    for parent, name in FacilityLocation.objects.filter(
        facility=facility, form="bd"
    ).values_list("parent_id", "name"):
        taken.setdefault(parent, []).append(name)
    names = next_names(ward, taken, data.count, data.prefix)
    order = split_name(names[0])[1] if names else 0
    for index, name in enumerate(names):
        made = view.handle_create(
            {
                "name": name,
                "description": "",
                "status": "active",
                "operational_status": "U",
                "form": "bd",
                "mode": "instance",
                "parent": str(ward.external_id),
                "organizations": [],
                "sort_index": min(order + index, 10000),
            }
        )
        # In a ward of another category, these beds keep the one that was chosen.
        if category and data.ward:
            LocationCategory.objects.create(
                location=FacilityLocation.objects.get(external_id=made["id"]),
                category=category,
                updated_by=request.user,
            )
    return ward, names


def rename(request, location, name):
    view = locations(request, location.facility)
    view.authorize_update({}, location)
    if (
        FacilityLocation.objects.filter(
            facility=location.facility, parent=location.parent, name__iexact=name
        )
        .exclude(pk=location.pk)
        .exists()
    ):
        raise Conflict("There is already one with this name here")
    location.name = name
    location.updated_by = request.user
    location.save()
    # Beds keep a copy of their ward's name.
    FacilityLocation.objects.filter(parent_cache__contains=[location.pk]).update(
        cached_parent_json={}
    )


def remove(request, location):
    """Old stays and bills keep pointing at it; it is only no longer offered."""
    view = locations(request, location.facility)
    view.authorize_update({}, location)
    location = lock_bed(location.pk)
    if BedBooking.objects.filter(
        bed=location, status=BOOKED, end__gt=care_now()
    ).exists():
        raise Conflict("Cancel this bed's bookings first")
    if (
        location.form != "bd"
        and FacilityLocation.objects.filter(parent=location).exists()
    ):
        raise Conflict("Remove this ward's beds first")
    view.validate_destroy(location)
    view.perform_destroy(location)
