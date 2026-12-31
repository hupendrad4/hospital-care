from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum

from care.emr.models.resource_category import merge_monetary_components
from pydantic import (
    UUID4,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

MAX_BOOKING = timedelta(days=90)


class Spec(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Color(str, Enum):
    slate = "slate"
    green = "green"
    blue = "blue"
    purple = "purple"
    amber = "amber"
    rose = "rose"
    teal = "teal"


class CategorySpec(Spec):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=255)
    amenities: list[str] = Field(default=[], max_length=12)
    color: Color = Color.slate
    sort_index: int = Field(default=0, ge=0, le=1000)
    charge_definition: UUID4 | None = None
    # Rupees a day. Typed here, it is written into the price list.
    price: Decimal | None = Field(default=None, ge=0, le=10_000_000, decimal_places=2)

    @field_validator("amenities")
    @classmethod
    def short_amenities(cls, value):
        value = [item.strip() for item in value if item.strip()]
        if any(len(item) > 60 for item in value):  # noqa: PLR2004
            raise ValueError("Keep each facility under 60 characters")
        return value


class LocationCategorySpec(Spec):
    location: UUID4
    category: UUID4 | None = None


class AddBedsSpec(Spec):
    """More beds in a ward, or a new ward with its first beds."""

    ward: UUID4 | None = None
    ward_name: str = Field(default="", max_length=100)
    inside: UUID4 | None = None
    departments: list[UUID4] = Field(default=[], max_length=20)
    count: int = Field(ge=0, le=100)
    prefix: str = Field(default="", max_length=20)
    category: UUID4 | None = None

    @model_validator(mode="after")
    def says_where(self):
        if not self.ward and not self.ward_name:
            raise ValueError("Enter the ward's name")
        if self.ward and not self.count:
            raise ValueError("Enter how many beds")
        return self


class RenameSpec(Spec):
    location: UUID4
    name: str = Field(min_length=1, max_length=100)


class RemoveSpec(Spec):
    location: UUID4


class PeriodSpec(Spec):
    start: datetime
    end: datetime

    @field_validator("start", "end")
    @classmethod
    def has_timezone(cls, value):
        if value.tzinfo is None:
            raise ValueError("Give a time zone")
        return value

    @model_validator(mode="after")
    def in_order(self):
        if self.end <= self.start:
            raise ValueError("The end must be after the start")
        if self.end - self.start > MAX_BOOKING:
            raise ValueError("A booking can be at most 90 days long")
        return self


class BookingSpec(PeriodSpec):
    patient: UUID4 | None = None
    patient_name: str = Field(default="", max_length=200)
    phone_number: str = Field(default="", max_length=20)
    note: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def says_who(self):
        if not self.patient:
            if not self.patient_name:
                raise ValueError("Enter the patient's name")
            if sum(c.isdigit() for c in self.phone_number) < 10:  # noqa: PLR2004
                raise ValueError("Enter a phone number with at least 10 digits")
        return self


class CancelSpec(Spec):
    reason: str = Field(min_length=1, max_length=500)


class AssignSpec(Spec):
    encounter: UUID4
    booking: UUID4 | None = None


class BedStatus(str, Enum):
    free = "free"
    cleaning = "cleaning"
    out_of_use = "out_of_use"


class StatusSpec(Spec):
    status: BedStatus
    reason: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def reason_given(self):
        if self.status == BedStatus.out_of_use and not self.reason:
            raise ValueError("Say why the bed is out of use")
        return self


def base_price(definition):
    """The daily price before tax and discount, as in the price list."""
    if not definition:
        return None
    amounts = [
        Decimal(str(c["amount"]))
        for c in definition.price_components
        if c.get("monetary_component_type") == "base" and c.get("amount") is not None
    ]
    return str(sum(amounts)) if amounts else None


def has_tax(definition):
    """Whether tax is added to the price, from the item or its price-list group."""
    if not definition:
        return False
    components = definition.price_components
    if definition.category:
        components = merge_monetary_components(
            definition.category.calculated_monetary_components, components
        )
    return any(c.get("monetary_component_type") == "tax" for c in components)


def category_json(category):
    definition = category.charge_definition
    return {
        "id": str(category.external_id),
        "name": category.name,
        "description": category.description,
        "amenities": category.amenities,
        "color": category.color,
        "sort_index": category.sort_index,
        "charge_definition": str(definition.external_id) if definition else None,
        "price": base_price(definition),
        "taxed": has_tax(definition),
        "charge_from": category.charge_from.isoformat(),
    }


def booking_json(booking):
    return {
        "id": str(booking.external_id),
        "bed": {"id": str(booking.bed.external_id), "name": booking.bed.name},
        "patient_name": booking.patient_name,
        "phone_number": booking.phone_number,
        "start": booking.start,
        "end": booking.end,
        "status": booking.status,
        "note": booking.note,
        "cancel_reason": booking.cancel_reason,
    }


def encounter_json(encounter):
    bed = encounter.current_location
    return {
        "id": str(encounter.external_id),
        "status": encounter.status,
        "encounter_class": encounter.encounter_class,
        "patient": {
            "id": str(encounter.patient.external_id),
            "name": encounter.patient.name,
            "gender": encounter.patient.gender,
            "year_of_birth": encounter.patient.year_of_birth,
        },
        "bed": bed.name if bed and bed.form == "bd" else None,
    }
