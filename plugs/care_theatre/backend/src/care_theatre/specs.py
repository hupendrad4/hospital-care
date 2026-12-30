import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from care.emr.resources.base import EMRResource, model_from_cache
from care.emr.resources.common.coding import Coding
from care.emr.resources.user.spec import UserSpec
from django.utils.timezone import localdate
from pydantic import (
    UUID4,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
    model_validator,
)

from care_theatre.checklists import STAGES
from care_theatre.constants import (
    MAX_DURATION,
    CaseStatus,
    ItemKind,
    Laterality,
    NoteKind,
    Priority,
    TeamRole,
)
from care_theatre.models import (
    CaseEvent,
    CaseItem,
    ChecklistSignoff,
    SurgeryCase,
    TheatreNote,
    TheatreRoom,
)

ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=10000)]
Reason = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
]
USER_FIELDS = ("id", "username", "first_name", "last_name", "prefix", "suffix")


def user_brief(user_id):
    """Enough to show a name. UserSpec also carries phone numbers and roles."""
    user = model_from_cache(UserSpec, id=user_id) if user_id else None
    return {field: user.get(field) for field in USER_FIELDS} if user else None


def uuid(text):
    """A UUID from the address, or a 400 when it is not one."""
    return TypeAdapter(UUID).validate_python(text)


def batch_of(product):
    """The lot number and expiry date CARE keeps for a product, if any."""
    expiry = product.expiration_date
    return {
        "lot_number": str((product.batch or {}).get("lot_number") or "")[:100],
        "expiry_date": localdate(expiry) if expiry else None,
    }


def stock_json(row):
    batch = batch_of(row.product)
    return {
        "id": str(row.external_id),
        "name": row.product.product_knowledge.name,
        "location": row.location.name,
        "available": f"{row.net_content.normalize():f}",
        "has_price": row.product.charge_item_definition_id is not None,
        "expired": bool(batch["expiry_date"] and batch["expiry_date"] < localdate()),
        **batch,
    }


# Requests


class RoomCreateSpec(BaseModel):
    location: UUID4


class RoomUpdateSpec(BaseModel):
    is_active: bool


class TeamMemberSpec(BaseModel):
    user: UUID4
    role: TeamRole


class CasePlanSpec(BaseModel):
    """The full editable record. Status, room and times have their own actions."""

    procedure_name: Annotated[ShortText, StringConstraints(min_length=1)]
    procedure_code: Coding | None = None
    laterality: Laterality
    indication: LongText = ""
    priority: Priority = Priority.elective
    surgeon: UUID4
    anaesthetist: UUID4 | None = None
    team: list[TeamMemberSpec] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def check_team(self):
        if len({member.user for member in self.team}) != len(self.team):
            raise ValueError("Each person can only have one team role")
        return self


class CaseCreateSpec(CasePlanSpec):
    encounter: UUID4


class CaseUpdateSpec(CasePlanSpec):
    # The value read when the form was opened, so an old form cannot undo a change.
    modified_date: AwareDatetime


class ScheduleSpec(BaseModel):
    room: UUID4
    scheduled_start: AwareDatetime
    scheduled_end: AwareDatetime

    @model_validator(mode="after")
    def check_times(self):
        if self.scheduled_end <= self.scheduled_start:
            raise ValueError("The end time must be after the start time")
        if self.scheduled_end - self.scheduled_start > MAX_DURATION:
            raise ValueError("A booking cannot be longer than 24 hours")
        return self


class TransitionSpec(BaseModel):
    status: CaseStatus
    reason: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=1000)
    ] = ""
    occurred_at: AwareDatetime | None = None


class ReasonSpec(BaseModel):
    reason: Reason


class AnswerSpec(BaseModel):
    key: str
    response: Literal["confirmed", "not_done", "not_applicable"]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""


class SignChecklistSpec(BaseModel):
    stage: Literal[tuple(STAGES)]
    responses: list[AnswerSpec]

    @model_validator(mode="after")
    def check_responses(self):
        items = {item["key"]: item for item in STAGES[self.stage]["items"]}
        if sorted(answer.key for answer in self.responses) != sorted(items):
            raise ValueError("Answer every item on the checklist exactly once")
        for answer in self.responses:
            text = items[answer.key]["text"]
            if items[answer.key]["critical"] and answer.response != "confirmed":
                msg = f"Must be confirmed before signing: {text}"
                raise ValueError(msg)
            if answer.response == "not_done" and not answer.note:
                msg = f"Explain why this was not done: {text}"
                raise ValueError(msg)
        return self

    def snapshot(self):
        answers = {answer.key: answer for answer in self.responses}
        return [
            {
                **item,
                "response": answers[item["key"]].response,
                "note": answers[item["key"]].note,
            }
            for item in STAGES[self.stage]["items"]
        ]


class OperationContent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    procedure_performed: LongText = ""
    findings: LongText = ""
    technique: LongText = ""
    closure: LongText = ""
    complications: LongText = ""
    estimated_blood_loss_ml: int | None = Field(default=None, ge=0, le=50000)
    specimens: LongText = ""
    drains: LongText = ""
    postoperative_plan: LongText = ""


class AnaesthesiaContent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    technique: (
        Literal["general", "spinal", "epidural", "regional", "local", "sedation"] | None
    ) = None
    asa_grade: int | None = Field(default=None, ge=1, le=6)
    airway: LongText = ""
    medicines_given: LongText = ""
    fluids_and_blood: LongText = ""
    monitoring: LongText = ""
    events: LongText = ""
    handover: LongText = ""


CONTENT = {
    NoteKind.operation: OperationContent,
    NoteKind.anaesthesia: AnaesthesiaContent,
}
REQUIRED_TO_SIGN = {
    NoteKind.operation: (
        "procedure_performed",
        "findings",
        "technique",
        "complications",
        "postoperative_plan",
    ),
    NoteKind.anaesthesia: ("technique", "medicines_given", "events", "handover"),
}


def clean_content(kind, content):
    return CONTENT[NoteKind(kind)].model_validate(content).model_dump(mode="json")


def missing_to_sign(kind, content):
    return [f for f in REQUIRED_TO_SIGN[NoteKind(kind)] if not content.get(f)]


class NoteCreateSpec(BaseModel):
    kind: NoteKind
    content: dict


class NoteUpdateSpec(BaseModel):
    revision: int
    content: dict


class NoteSignSpec(BaseModel):
    revision: int


class NoteAmendSpec(BaseModel):
    reason: Reason
    content: dict


class ItemCreateSpec(BaseModel):
    kind: ItemKind
    # The stock taken. Its product then gives the name, lot number and expiry date.
    stock: UUID4 | None = None
    name: ShortText = ""
    manufacturer: ShortText = ""
    lot_number: Annotated[ShortText, StringConstraints(max_length=100)] = ""
    serial_number: Annotated[ShortText, StringConstraints(max_length=100)] = ""
    expiry_date: datetime.date | None = None
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)

    @model_validator(mode="after")
    def check_name_and_tracing(self):
        if self.stock:
            return self
        if not self.name:
            raise ValueError("Enter the item's name")
        if self.kind == ItemKind.implant and not (
            self.lot_number or self.serial_number
        ):
            raise ValueError("An implant needs a lot number or a serial number")
        return self


class ChargeSpec(BaseModel):
    charge_item_definition: str
    quantity: int = Field(default=1, ge=1, le=100)


# Responses


class RoomReadSpec(EMRResource):
    __model__ = TheatreRoom
    __exclude__ = ["location", "facility"]

    id: UUID4 | None = None
    is_active: bool
    location: dict

    @classmethod
    def perform_extra_serialization(cls, mapping, obj):
        mapping["id"] = obj.external_id
        mapping["location"] = {
            "id": str(obj.location.external_id),
            "name": obj.location.name,
            "status": obj.location.status,
        }


class CaseListSpec(EMRResource):
    """What a schedule shows. Clinical detail is only in CaseReadSpec."""

    __model__ = SurgeryCase
    __exclude__ = ["patient", "encounter", "surgeon", "anaesthetist", "room"]

    id: UUID4 | None = None
    status: str
    priority: str
    procedure_name: str
    laterality: str
    scheduled_start: datetime.datetime | None = None
    scheduled_end: datetime.datetime | None = None
    anaesthesia_start: datetime.datetime | None = None
    actual_start: datetime.datetime | None = None
    actual_end: datetime.datetime | None = None
    patient: dict
    encounter: UUID4
    surgeon: dict | None = None
    anaesthetist: dict | None = None
    room: dict | None = None

    @classmethod
    def perform_extra_serialization(cls, mapping, obj):
        mapping["id"] = obj.external_id
        mapping["patient"] = {
            "id": str(obj.patient.external_id),
            "name": obj.patient.name,
            "gender": obj.patient.gender,
            "year_of_birth": obj.patient.year_of_birth,
        }
        mapping["encounter"] = obj.encounter.external_id
        mapping["surgeon"] = user_brief(obj.surgeon_id)
        mapping["anaesthetist"] = user_brief(obj.anaesthetist_id)
        if obj.room:
            mapping["room"] = RoomReadSpec.serialize(obj.room).to_json()


class EventReadSpec(EMRResource):
    __model__ = CaseEvent

    id: UUID4 | None = None
    action: str
    from_status: str
    to_status: str
    reason: str
    details: dict
    created_date: datetime.datetime
    created_by: dict | None = None

    @classmethod
    def perform_extra_serialization(cls, mapping, obj):
        mapping["id"] = obj.external_id
        mapping["created_by"] = user_brief(obj.created_by_id)


class SignoffReadSpec(EMRResource):
    __model__ = ChecklistSignoff

    id: UUID4 | None = None
    stage: str
    version: str
    items: list[dict]
    signed_at: datetime.datetime
    signed_by: dict | None = None
    voided_at: datetime.datetime | None = None
    voided_by: dict | None = None
    void_reason: str

    # EMRResource uses "version" for the spec itself, so restore the wording's.
    @classmethod
    def serialize(cls, obj, *args, **kwargs):
        result = super().serialize(obj, *args, **kwargs)
        result.version = obj.version
        return result

    @classmethod
    def perform_extra_serialization(cls, mapping, obj):
        mapping["id"] = obj.external_id
        mapping["signed_by"] = user_brief(obj.signed_by_id)
        mapping["voided_by"] = user_brief(obj.voided_by_id)


class NoteReadSpec(EMRResource):
    __model__ = TheatreNote

    id: UUID4 | None = None
    kind: str
    content: dict
    revision: int
    signed_at: datetime.datetime | None = None
    signed_by: dict | None = None
    amends: UUID4 | None = None
    amendment_reason: str
    created_date: datetime.datetime
    modified_date: datetime.datetime
    created_by: dict | None = None
    updated_by: dict | None = None

    @classmethod
    def perform_extra_serialization(cls, mapping, obj):
        mapping["id"] = obj.external_id
        mapping["amends"] = obj.amends.external_id if obj.amends else None
        for field in ("signed_by", "created_by", "updated_by"):
            mapping[field] = user_brief(getattr(obj, f"{field}_id"))


class ItemReadSpec(EMRResource):
    __model__ = CaseItem

    id: UUID4 | None = None
    kind: str
    name: str
    manufacturer: str
    lot_number: str
    serial_number: str
    expiry_date: datetime.date | None = None
    quantity: Decimal
    expired_when_used: bool = False
    stock_location: str | None = None
    price: str | None = None
    created_date: datetime.datetime
    created_by: dict | None = None
    voided_at: datetime.datetime | None = None
    voided_by: dict | None = None
    void_reason: str

    @classmethod
    def perform_extra_serialization(cls, mapping, obj):
        mapping["id"] = obj.external_id
        mapping["expired_when_used"] = bool(
            obj.expiry_date and obj.expiry_date < localdate(obj.created_date)
        )
        if obj.dispense:
            mapping["stock_location"] = obj.dispense.location.name
            if obj.dispense.charge_item:
                mapping["price"] = str(obj.dispense.charge_item.total_price)
        mapping["created_by"] = user_brief(obj.created_by_id)
        mapping["voided_by"] = user_brief(obj.voided_by_id)


class CaseReadSpec(CaseListSpec):
    procedure_code: dict | None = None
    indication: str
    team: list[dict]
    created_date: datetime.datetime
    modified_date: datetime.datetime
    signoffs: list[dict]
    notes: list[dict]
    items: list[dict]
    events: list[dict]
    charge_item: dict | None = None

    @classmethod
    def perform_extra_serialization(cls, mapping, obj):
        super().perform_extra_serialization(mapping, obj)
        mapping["team"] = [
            {"role": member["role"], "user": user_brief(member["user_id"])}
            for member in obj.team
        ]
        for name, spec, related in (
            ("signoffs", SignoffReadSpec, ()),
            ("notes", NoteReadSpec, ("amends",)),
            (
                "items",
                ItemReadSpec,
                ("dispense__location", "dispense__charge_item"),
            ),
            ("events", EventReadSpec, ()),
        ):
            rows = getattr(obj, name).filter(deleted=False).order_by("id")
            if related:
                rows = rows.select_related(*related)
            mapping[name] = [spec.serialize(row).to_json() for row in rows]
        if obj.charge_item:
            mapping["charge_item"] = {
                "id": str(obj.charge_item.external_id),
                "title": obj.charge_item.title,
                "status": obj.charge_item.status,
                "total_price": str(obj.charge_item.total_price),
            }
