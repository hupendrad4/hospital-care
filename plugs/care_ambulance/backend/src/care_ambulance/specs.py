"""What the screens may send."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from care.utils.time_util import care_now
from pydantic import (
    UUID4,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from care_ambulance.models import VehicleKind

FEWEST_DIGITS = 10
MAX_ODOMETER = 2_000_000
MAX_AHEAD = timedelta(days=90)
MAX_TRIP = timedelta(days=7)
A_YEAR = timedelta(days=366)


class Spec(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class CallSpec(Spec):
    kind: Literal["to_hospital", "transfer", "home"]
    urgency: Literal["emergency", "urgent", "routine"]
    caller_name: str = Field(min_length=1, max_length=200)
    caller_phone: str = Field(max_length=20)
    patient_name: str = Field("", max_length=200)
    # The end that is this hospital may be left empty.
    pickup: str = Field("", max_length=500)
    drop: str = Field("", max_length=500)
    reason: str = Field("", max_length=500)
    # Empty means now.
    wanted_at: AwareDatetime | None = None

    @field_validator("caller_phone")
    @classmethod
    def enough_digits(cls, value):
        if sum(c.isdigit() for c in value) < FEWEST_DIGITS:
            raise ValueError("Enter a phone number with at least 10 digits")
        return value

    @model_validator(mode="after")
    def check_places(self):
        if self.kind == "to_hospital" and not self.pickup:
            raise ValueError("Enter where to pick up the patient")
        if self.kind != "to_hospital" and not self.drop:
            raise ValueError("Enter where to take the patient")
        return self


class NewCallSpec(CallSpec):
    encounter: UUID4 | None = None

    @field_validator("wanted_at")
    @classmethod
    def ahead(cls, value):
        if value and not care_now() < value < care_now() + MAX_AHEAD:
            raise ValueError("Choose a time in the next 90 days")
        return value


class PlanSpec(Spec):
    start: AwareDatetime | None = None
    until: AwareDatetime

    @model_validator(mode="after")
    def in_order(self):
        # A start in the past means "now": the dialog may have been open a while.
        now = care_now()
        self.start = max(self.start or now, now)
        if self.until <= self.start:
            raise ValueError("The time back must be after the start")
        if self.until - self.start > MAX_TRIP:
            raise ValueError("A trip can be at most 7 days long")
        return self


class AssignSpec(PlanSpec):
    vehicle: UUID4
    driver: UUID4
    helper: UUID4 | None = None
    # Why a vehicle is used although a certificate or its service has run out.
    expired_reason: str = Field("", max_length=500)
    # True to change the vehicle or crew of a trip that already has them.
    change: bool = False

    @model_validator(mode="after")
    def two_people(self):
        if self.driver == self.helper:
            raise ValueError("Choose two different people")
        return self


class StepSpec(Spec):
    # The step being done, so that two presses do not do two steps.
    step: Literal["left", "reached", "picked_up", "arrived", "finished"]
    odometer: int | None = Field(None, ge=0, le=MAX_ODOMETER)
    expired_reason: str = Field("", max_length=500)

    @model_validator(mode="after")
    def reading_given(self):
        if self.step in ("left", "finished") and self.odometer is None:
            raise ValueError("Enter the odometer reading")
        return self


class UntilSpec(Spec):
    until: AwareDatetime


class CancelSpec(Spec):
    reason: str = Field(min_length=1, max_length=500)
    odometer: int | None = Field(None, ge=0, le=MAX_ODOMETER)


class ReasonSpec(Spec):
    reason: str = Field(min_length=1, max_length=500)


class ReadingSpec(Spec):
    start: int = Field(ge=0, le=MAX_ODOMETER)
    end: int | None = Field(None, ge=0, le=MAX_ODOMETER)
    reason: str = Field(min_length=1, max_length=500)


class LinkSpec(Spec):
    encounter: UUID4 | None = None
    # Only say who the patient is. Such a trip is not added to a bill.
    patient_only: bool = False


class ChargeSpec(Spec):
    # What the button showed.
    amount: Decimal


class VehicleSpec(Spec):
    registration: str = Field(min_length=1, max_length=20)
    kind: VehicleKind
    equipment: list[str] = Field([], max_length=60)
    insurance_until: date | None = None
    fitness_until: date | None = None
    pollution_until: date | None = None
    service_due: date | None = None
    odometer: int = Field(0, ge=0, le=MAX_ODOMETER)

    @field_validator("registration")
    @classmethod
    def same_writing(cls, value):
        return " ".join(value.upper().split())

    @field_validator("equipment")
    @classmethod
    def tidy(cls, value):
        value = list(dict.fromkeys(item.strip() for item in value if item.strip()))
        if any(len(item) > 60 for item in value):  # noqa: PLR2004
            raise ValueError("Keep each item under 60 characters")
        return value


class StateSpec(Spec):
    state: Literal["available", "servicing", "out_of_use"]
    reason: str = Field("", max_length=300)

    @model_validator(mode="after")
    def reason_given(self):
        if self.state != "available" and not self.reason:
            raise ValueError("Enter a reason")
        return self


class EquipmentSpec(Spec):
    missing: list[str] = Field([], max_length=60)


class CrewSpec(Spec):
    user: UUID4
    may_drive: bool
    licence_until: date | None = None

    @model_validator(mode="after")
    def licence_given(self):
        if self.may_drive and not self.licence_until:
            raise ValueError("Enter the last day of the driving licence")
        return self


class PriceSpec(Spec):
    kind: VehicleKind
    # Empty takes the price away.
    charge_definition: UUID4 | None = None
    included_km: int = Field(0, ge=0, le=5000)
    per_km: Decimal = Field(Decimal(0), ge=0, le=100_000, decimal_places=2)


class HistorySpec(Spec):
    first: date
    last: date
    offset: int = Field(0, ge=0)

    @model_validator(mode="after")
    def in_order(self):
        if self.first > self.last:
            raise ValueError("The first day must not be after the last day")
        if self.last - self.first >= A_YEAR:
            raise ValueError("Choose at most one year")
        return self
