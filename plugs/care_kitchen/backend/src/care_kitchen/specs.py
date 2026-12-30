import datetime
from decimal import Decimal
from typing import Literal

from care.utils.time_util import care_now
from django.utils.timezone import localdate
from pydantic import (
    UUID4,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

A_MONTH = datetime.timedelta(days=31)
A_WEEK = datetime.timedelta(days=7)
# The clock on a ward computer can be a little slow.
SLOW_CLOCK = datetime.timedelta(minutes=10)

Choice = Literal["vegetarian", "non_vegetarian", "egg", "jain"]


class Spec(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


def from_now(value):
    """No start means now. The past cannot be changed: those meals are eaten."""
    now = care_now()
    if value is None:
        return now
    if value < now - SLOW_CLOCK:
        raise ValueError("The start cannot be in the past")
    if value > now + A_MONTH:
        raise ValueError("Choose a start within the next month")
    return max(value, now)


class OrderSpec(Spec):
    diet: UUID4
    choice: Choice
    avoid: str = Field("", max_length=300)
    instructions: str = Field("", max_length=500)
    start: AwareDatetime | None = None
    # The newest order on the screen of the person ordering, or None.
    seen: UUID4 | None

    @model_validator(mode="after")
    def check_start(self):
        self.start = from_now(self.start)
        return self


class HoldSpec(Spec):
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None
    reason: str = Field("", max_length=500)
    # The one whose times are being changed. It ends even if the new times are later.
    replaces: UUID4 | None = None

    @model_validator(mode="after")
    def check_times(self):
        self.start = from_now(self.start)
        if self.end and self.end <= self.start:
            raise ValueError("The end must be after the start")
        return self


class ListSpec(Spec):
    day: datetime.date = Field(default_factory=localdate)
    meal: UUID4 | None = None

    @field_validator("day")
    @classmethod
    def near(cls, value):
        if value > localdate() + A_WEEK:
            raise ValueError("Choose a day within the next week")
        return value


class SeenSpec(Spec):
    encounter: UUID4
    # The stamp of the row on the screen of the person marking it.
    seen: str = Field(min_length=1, max_length=64)


class MarkSpec(Spec):
    day: datetime.date
    meal: UUID4
    status: Literal["to_prepare", "prepared", "delivered", "not_eaten"]
    reason: str = Field("", max_length=300)
    trays: list[SeenSpec] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def check_reason(self):
        if self.status == "not_eaten" and not self.reason:
            raise ValueError("Say why the meal was not eaten")
        return self


class ExtraSpec(Spec):
    day: datetime.date
    meal: UUID4
    choice: Choice
    quantity: int = Field(1, ge=1, le=10)
    note: str = Field("", max_length=200)


class ReasonSpec(Spec):
    reason: str = Field(min_length=1, max_length=300)


class DietTypeSpec(Spec):
    name: str = Field(min_length=1, max_length=60)


class MealSpec(Spec):
    name: str = Field(min_length=1, max_length=40)
    serve_time: datetime.time
    cutoff_time: datetime.time
    visitor_price: UUID4 | None = None


def price_of(definition):
    """The price before tax and discount, as in the price list."""
    if not definition or definition.status != "active":
        return None
    amounts = [
        Decimal(str(part["amount"]))
        for part in definition.price_components
        if part.get("monetary_component_type") == "base"
        and part.get("amount") is not None
    ]
    return str(sum(amounts)) if amounts else None


def name_of(user):
    return user and (user.get_full_name() or user.username)


def meal_json(meal):
    return {
        "id": str(meal.external_id),
        "name": meal.name,
        "serve_time": meal.serve_time.strftime("%H:%M"),
        "cutoff_time": meal.cutoff_time.strftime("%H:%M"),
    }


def step_json(step):
    return {
        "status": step.status,
        "at": step.created_date,
        "by": name_of(step.created_by),
        "reason": step.reason,
    }


def row_json(row):
    """All the kitchen gets about a patient. Nothing clinical may be added here."""
    prepared = row.tray and row.changes
    return {
        "encounter": str(row.encounter.external_id),
        "name": row.encounter.patient.name,
        "ward": row.place["ward"],
        "bed": row.place["bed"],
        "state": row.state,
        "status": row.status,
        "seen": row.stamp,
        **row.plate,
        "changes": row.changes,
        "late": row.late,
        # What is on the tray now, when that is no longer right.
        "was": {
            **row.tray.plate,
            "ward": row.tray.place["ward"],
            "bed": row.tray.place["bed"],
        }
        if prepared
        else None,
        "hold": {"start": row.hold.start, "end": row.hold.end} if row.hold else None,
        "wait_until": row.wait and row.wait.end,
        "steps": [step_json(step) for step in row.tray.steps.all()] if row.tray else [],
    }


def order_json(order):
    return {
        "id": str(order.external_id),
        "diet": order.diet_name,
        "diet_id": str(order.diet.external_id),
        "choice": order.choice,
        "avoid": order.avoid,
        "instructions": order.instructions,
        "start": order.start,
        "by": name_of(order.created_by),
        "at": order.created_date,
    }


def hold_json(hold):
    return {
        "id": str(hold.external_id),
        "start": hold.start,
        "end": hold.end,
        "reason": hold.reason,
        "withdrawn": hold.withdrawn,
        "by": name_of(hold.created_by),
        "at": hold.created_date,
    }


def extra_json(extra):
    return {
        "id": str(extra.external_id),
        "meal": extra.meal.name,
        "day": extra.day,
        "quantity": extra.quantity,
        "choice": extra.choice,
        "note": extra.note,
        "status": extra.status,
    }
