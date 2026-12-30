"""What each request may contain."""

import datetime
import re
from typing import Annotated, Literal

from pydantic import (
    UUID4,
    AfterValidator,
    AwareDatetime,
    BaseModel,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from care_bloodbank.constants import (
    COMPONENTS,
    CROSSMATCH_HOURS_MOST,
    GROUPS,
    REACTIONS,
    RETURN_MINUTES,
)


def text(most, least=1):
    return Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=least, max_length=most),
    ]


def one_of(values, message):
    def check(value):
        if value not in values:
            raise ValueError(message)
        return value

    return Annotated[str, AfterValidator(check)]


def tidy_number(value):
    """A scanner, a keyboard and a hurry must all give the same number."""
    value = re.sub(r"\s+", "", value).upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9/_.-]{0,39}", value):
        msg = "Use letters, digits and - / . _ only"
        raise ValueError(msg)
    return value


Number = Annotated[str, AfterValidator(tidy_number)]
Group = one_of(GROUPS, "Choose a blood group with + or -")
Component = one_of(COMPONENTS, "Choose what kind of blood")
Reason = text(1000)


class BagSpec(BaseModel):
    bag_number: Number
    component: Component
    volume_ml: int = Field(gt=0, le=1000)
    expires_at: AwareDatetime
    storage: text(100, 0) = ""


class ReceiveSpec(BaseModel):
    number: Number
    source: Literal["centre", "own"]
    source_name: text(200, 0) = ""
    licence: text(100, 0) = ""
    reference: text(200, 0) = ""
    donor: UUID4 | None = None
    collected_at: AwareDatetime
    group: Group
    bags: list[BagSpec] = Field(min_length=1, max_length=6)

    @model_validator(mode="after")
    def check_source(self):
        if self.source == "centre" and not (self.source_name and self.licence):
            msg = "Enter the blood centre's name and licence number"
            raise ValueError(msg)
        if self.source == "centre" and self.donor:
            msg = "Donors are only for blood collected in this hospital"
            raise ValueError(msg)
        return self


class ScreenSpec(BaseModel):
    # {test: "reactive" or "non_reactive"}. Never a default: silence is not a result.
    results: dict[str, Literal["reactive", "non_reactive"]] = Field(min_length=1)
    from_label: bool
    method: text(200, 0) = ""


class GroupSpec(BaseModel):
    group: Group


class CorrectSpec(GroupSpec):
    reason: Reason


class ReasonSpec(BaseModel):
    reason: Reason


class StorageSpec(BaseModel):
    storage: text(100)


class SampleSpec(BaseModel):
    number: Number
    collected_at: AwareDatetime
    collected_by: UUID4 | None = None


class MatchSpec(BaseModel):
    unit: UUID4
    sample: UUID4
    compatible: bool
    method: text(200, 0) = ""


class RequestSpec(BaseModel):
    encounter: UUID4
    component: Component
    units: int = Field(ge=1, le=20)
    urgency: Literal["routine", "urgent", "emergency"]
    needed_by: AwareDatetime
    reason: Reason
    consent: bool
    consent_note: text(500, 0) = ""
    doctor: UUID4

    @model_validator(mode="after")
    def check_consent(self):
        # NBTC 8.15.1: the request says whether consent was taken.
        if not self.consent and not self.consent_note:
            msg = "Say why the patient or family could not be asked"
            raise ValueError(msg)
        return self


class UnitChoice(BaseModel):
    unit: UUID4


class UnreserveSpec(UnitChoice):
    reason: Reason


class EmergencySpec(BaseModel):
    reason: Reason
    doctor: UUID4
    # NBTC 8.19.8.1: the treating doctor's written and signed request.
    signed_request: Literal[True]
    accept_rh_positive: bool = False


class IssueSpec(UnitChoice):
    bag_number: Number
    taken_by: text(200)
    # NBTC 8.19.6: every bag is looked at before it leaves.
    looks_normal: Literal[True]
    red_cells_seen: bool = False
    emergency: EmergencySpec | None = None


class CheckSpec(BaseModel):
    bag_number: Number
    # NBTC 11.2.3: two things that identify the patient, checked with the patient.
    name_confirmed: Literal[True]
    second_id_confirmed: Literal[True]
    group_and_expiry_confirmed: Literal[True]


class EndSpec(BaseModel):
    given_ml: int | None = Field(None, ge=0, le=1000)


class ReactionSpec(EndSpec):
    kind: one_of(REACTIONS, "Choose the kind of reaction")
    action_taken: text(2000)
    stop: bool
    noticed_at: AwareDatetime | None = None


class ReturnSpec(BaseModel):
    kept_cold: bool = False
    unopened: bool = False
    looks_normal: bool = False
    thawed: bool = True
    note: text(1000, 0) = ""


class DonorSpec(BaseModel):
    name: text(200)
    phone: text(20)
    sex: Literal["male", "female", "other"]
    group: Group | Literal[""] = ""
    last_donation: datetime.date | None = None
    deferred: bool = False
    deferred_until: datetime.date | None = None
    deferral_reason: text(500, 0) = ""

    @field_validator("phone")
    @classmethod
    def check_phone(cls, value):
        if not re.fullmatch(r"\+?[0-9 -]{8,19}", value):
            msg = "Enter a phone number"
            raise ValueError(msg)
        return value

    @model_validator(mode="after")
    def check_deferral(self):
        if self.deferred and not self.deferral_reason:
            msg = "Say why this person may not give blood"
            raise ValueError(msg)
        if not self.deferred:
            self.deferred_until, self.deferral_reason = None, ""
        return self


class SetupSpec(BaseModel):
    licence: text(100, 0) = ""
    crossmatch_hours: int = Field(ge=1, le=CROSSMATCH_HOURS_MOST)
    return_minutes: int = Field(ge=1, le=RETURN_MINUTES)
    expiring_days: int = Field(ge=1, le=60)
    strict_platelets: bool
    extra_tests: list[text(60)] = Field(max_length=10)
    low_levels: dict[Component, dict[Group, Annotated[int, Field(ge=0, le=999)]]]
    prices: dict[Component, UUID4 | None]


class RangeSpec(BaseModel):
    start: datetime.date
    end: datetime.date

    @model_validator(mode="after")
    def check_range(self):
        if self.start > self.end:
            msg = "The first day must not be after the last day"
            raise ValueError(msg)
        if self.end - self.start > datetime.timedelta(days=366):
            msg = "Choose at most one year"
            raise ValueError(msg)
        return self
