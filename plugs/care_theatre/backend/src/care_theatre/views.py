from care.emr.api.viewsets.base import (
    EMRBaseViewSet,
    EMRListMixin,
    EMRRetrieveMixin,
)
from care.emr.models import ChargeItemDefinition, Encounter, FacilityLocation
from care.emr.models.organization import FacilityOrganizationUser
from care.emr.resources.charge_item.apply_charge_item_definition import (
    apply_charge_item_definition,
)
from care.emr.resources.charge_item.spec import CHARGE_ITEM_CANCELLED_STATUS
from care.emr.resources.charge_item_definition.spec import (
    ChargeItemDefinitionStatusOptions,
)
from care.facility.models import Facility
from care.security.authorization.base import AuthorizationController
from care.security.models import RolePermission
from care.users.models import User
from care.utils.filters.multiselect import MultiSelectFilter
from care.utils.shortcuts import get_object_or_404
from care.utils.time_util import care_now
from django.db import transaction
from django.db.models import F, Q
from django_filters import rest_framework as filters
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from care_theatre import specs
from care_theatre.checklists import STAGES, VERSION
from care_theatre.constants import (
    BOOKED,
    ITEM_STATUSES,
    NOTE_STATUSES,
    SIGNABLE_IN,
    CaseStatus,
    NoteKind,
)
from care_theatre.models import (
    CaseItem,
    ChecklistSignoff,
    SurgeryCase,
    TheatreNote,
    TheatreRoom,
)
from care_theatre.permissions import TheatrePermissions
from care_theatre.services import (
    Conflict,
    active_signoff,
    conflicts_as_409,
    move,
    record,
    void_signoffs,
)
from care_theatre.stock import return_stock, take_stock, usable_stock

CASE_RELATED = (
    "facility",
    "patient",
    "encounter__current_location",
    "room__location",
    "charge_item",
)
OPERATION_FIELDS = ("procedure_name", "procedure_code", "laterality", "surgeon_id")
PLAN_FIELDS = (*OPERATION_FIELDS, "indication", "priority")


def allowed(name, user, obj):
    return AuthorizationController.call(name, user, obj)


class TheatreViewSet(EMRBaseViewSet):
    """Every request is scoped to, and authorized for, the facility in its URL."""

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.facility = get_object_or_404(
            Facility, external_id=kwargs["facility_external_id"]
        )
        self.require("can_view_theatre_schedule_in_facility")

    def require(self, name, obj=None):
        if not allowed(name, self.request.user, obj or self.facility):
            raise PermissionDenied("You do not have permission to do this")

    def case_queryset(self):
        return SurgeryCase.objects.filter(facility=self.facility).select_related(
            *CASE_RELATED
        )

    def open_case(self, external_id, *, lock=False):
        queryset = self.case_queryset()
        if lock:
            queryset = queryset.select_for_update(of=("self",))
        case = get_object_or_404(queryset, external_id=external_id)
        self.require("can_open_theatre_case", case)
        return case


class ConfigViewSet(TheatreViewSet):
    PERMISSIONS = {
        "manage_rooms": "can_manage_theatre_room_in_facility",
        "write_case": "can_write_theatre_case_in_facility",
        "progress_case": "can_progress_theatre_case_in_facility",
        "sign_checklist": "can_sign_theatre_checklist_in_facility",
        "write_note": "can_write_theatre_note_in_facility",
        "charge": "can_create_charge_item_in_facility",
    }

    def list(self, request, *args, **kwargs):
        return Response(
            {
                "permissions": {
                    key: bool(allowed(name, request.user, self.facility))
                    for key, name in self.PERMISSIONS.items()
                },
                "checklists": {"version": VERSION, "stages": STAGES},
                "required_to_sign": {
                    kind.value: fields
                    for kind, fields in specs.REQUIRED_TO_SIGN.items()
                },
            }
        )


class ClinicianViewSet(TheatreViewSet):
    """People who may be named as surgeon or anaesthetist here."""

    def list(self, request, *args, **kwargs):
        members = (
            FacilityOrganizationUser.objects.filter(
                organization__facility=self.facility,
                user__is_active=True,
                user__deleted=False,
                role__in=RolePermission.objects.filter(
                    permission__slug=TheatrePermissions.can_write_theatre_note.name
                ).values("role"),
            )
            .order_by("user__first_name", "user__last_name", "user_id")
            .values_list("user_id", flat=True)
        )
        return Response(
            {"results": [specs.user_brief(pk) for pk in dict.fromkeys(members)]}
        )


class RoomViewSet(EMRRetrieveMixin, EMRListMixin, TheatreViewSet):
    database_model = TheatreRoom
    pydantic_read_model = specs.RoomReadSpec

    def get_queryset(self):
        return (
            TheatreRoom.objects.filter(facility=self.facility)
            .select_related("location")
            .order_by("location__name", "id")
        )

    def create(self, request, *args, **kwargs):
        self.require("can_manage_theatre_room_in_facility")
        data = specs.RoomCreateSpec.model_validate(request.data)
        location = get_object_or_404(
            FacilityLocation, external_id=data.location, facility=self.facility
        )
        if location.form == "bd":
            raise ValidationError("A bed cannot be used as a theatre")
        if location.status != "active":
            raise ValidationError("This location is not active")
        with transaction.atomic():
            # One theatre per location; lock it so two requests cannot both add it.
            FacilityLocation.objects.select_for_update(no_key=True, of=("self",)).get(
                pk=location.pk
            )
            if TheatreRoom.objects.filter(location=location).exists():
                raise Conflict("This location is already a theatre")
            room = TheatreRoom.objects.create(
                facility=self.facility,
                location=location,
                created_by=request.user,
                updated_by=request.user,
            )
        return Response(self.serialize_retrieve(room))

    def update(self, request, *args, **kwargs):
        self.require("can_manage_theatre_room_in_facility")
        data = specs.RoomUpdateSpec.model_validate(request.data)
        with transaction.atomic():
            room = get_object_or_404(
                self.get_queryset().select_for_update(no_key=True, of=("self",)),
                external_id=kwargs["external_id"],
            )
            if not data.is_active and room.cases.filter(status__in=BOOKED).exists():
                raise Conflict("Move or cancel this theatre's bookings first")
            room.is_active = data.is_active
            room.updated_by = request.user
            room.save()
        return Response(self.serialize_retrieve(room))


class CaseFilters(filters.FilterSet):
    status = MultiSelectFilter(field_name="status")
    priority = MultiSelectFilter(field_name="priority")
    room = filters.UUIDFilter(field_name="room__external_id")
    surgeon = filters.UUIDFilter(field_name="surgeon__external_id")
    encounter = filters.UUIDFilter(field_name="encounter__external_id")
    patient = filters.UUIDFilter(field_name="patient__external_id")
    # Cases overlapping a window, so one that runs past midnight shows on both days.
    window_start = filters.IsoDateTimeFilter(
        field_name="scheduled_end", lookup_expr="gt"
    )
    window_end = filters.IsoDateTimeFilter(
        field_name="scheduled_start", lookup_expr="lt"
    )


class CaseViewSet(EMRListMixin, TheatreViewSet):
    # EMRModelViewSet is avoided: its upsert ignores facility scoping, and
    # surgery records are cancelled, never deleted.
    database_model = SurgeryCase
    pydantic_read_model = specs.CaseListSpec
    pydantic_retrieve_model = specs.CaseReadSpec
    filterset_class = CaseFilters
    filter_backends = [filters.DjangoFilterBackend]

    def get_queryset(self):
        return self.case_queryset().order_by(
            F("scheduled_start").asc(nulls_last=True), "id"
        )

    def respond(self, case):
        case = self.case_queryset().get(pk=case.pk)
        return Response(self.serialize_retrieve(case))

    def facility_user(self, external_id, label, *, clinician=False):
        user = User.objects.filter(external_id=external_id).first()
        if (
            not user
            or not FacilityOrganizationUser.objects.filter(
                user=user, organization__facility=self.facility
            ).exists()
        ):
            msg = f"The {label} does not work at this facility"
            raise ValidationError(msg)
        if clinician and not allowed(
            "can_write_theatre_note_in_facility", user, self.facility
        ):
            msg = f"The {label} cannot sign theatre notes"
            raise ValidationError(msg)
        return user

    def fill(self, case, data):
        case.procedure_name = data.procedure_name
        case.procedure_code = (
            data.procedure_code.model_dump(mode="json") if data.procedure_code else None
        )
        case.laterality = data.laterality.value
        case.indication = data.indication
        case.priority = data.priority.value
        case.surgeon = self.facility_user(data.surgeon, "surgeon", clinician=True)
        case.anaesthetist = (
            self.facility_user(data.anaesthetist, "anaesthetist", clinician=True)
            if data.anaesthetist
            else None
        )
        if case.anaesthetist == case.surgeon:
            msg = "The surgeon and the anaesthetist must be different people"
            raise ValidationError(msg)
        members = [
            (self.facility_user(member.user, "team member"), member.role.value)
            for member in data.team
        ]
        case.team = [{"user_id": user.id, "role": role} for user, role in members]
        case.team_users = [user.id for user, _ in members]
        case.updated_by = self.request.user

    def retrieve(self, request, *args, **kwargs):
        case = self.open_case(kwargs["external_id"])
        return Response(self.serialize_retrieve(case))

    def create(self, request, *args, **kwargs):
        self.require("can_write_theatre_case_in_facility")
        data = specs.CaseCreateSpec.model_validate(request.data)
        encounter = get_object_or_404(
            Encounter, external_id=data.encounter, facility=self.facility
        )
        self.require("can_update_encounter_clinical_data", encounter)
        case = SurgeryCase(
            facility=self.facility,
            encounter=encounter,
            patient=encounter.patient,
            created_by=request.user,
        )
        self.fill(case, data)
        with transaction.atomic():
            case.save()
            record(case, request.user, "created", from_status="")
        return self.respond(case)

    def update(self, request, *args, **kwargs):
        self.require("can_write_theatre_case_in_facility")
        with transaction.atomic():
            case = self.open_case(kwargs["external_id"], lock=True)
            data = specs.CaseUpdateSpec.model_validate(request.data)
            if case.status in (CaseStatus.completed, CaseStatus.cancelled):
                raise Conflict("A finished case cannot be edited")
            if data.modified_date != case.modified_date:
                raise Conflict(
                    "This case changed after you opened it. Reload the page and try again"
                )
            tracked = (*PLAN_FIELDS, "anaesthetist_id", "team")
            before = {field: getattr(case, field) for field in tracked}
            self.fill(case, data)
            changed = [f for f in tracked if getattr(case, f) != before[f]]
            if case.status not in (
                CaseStatus.requested,
                CaseStatus.scheduled,
            ) and set(changed) & set(PLAN_FIELDS):
                raise Conflict(
                    "The operation is locked once the patient is ready. "
                    "Return the case to scheduled to change it"
                )
            with conflicts_as_409():
                case.save()
            if changed:
                record(
                    case,
                    request.user,
                    "updated",
                    fields=[field.removesuffix("_id") for field in changed],
                )
            if set(changed) & set(OPERATION_FIELDS):
                void_signoffs(case, request.user, "The planned operation changed")
        return self.respond(case)

    @action(detail=True, methods=["POST"])
    def schedule(self, request, *args, **kwargs):
        self.require("can_write_theatre_case_in_facility")
        with transaction.atomic():
            case = self.open_case(kwargs["external_id"], lock=True)
            data = specs.ScheduleSpec.model_validate(request.data)
            if case.status not in (CaseStatus.requested, CaseStatus.scheduled):
                raise Conflict("Only a requested or scheduled case can be booked")
            # Queue bookings for one room so the loser gets a clean answer. The
            # exclusion constraints are what guarantee there is no overlap.
            room = get_object_or_404(
                TheatreRoom.objects.select_for_update(no_key=True),
                external_id=data.room,
                facility=self.facility,
            )
            if not room.is_active:
                raise ValidationError("This theatre is not in use")
            previous = case.status
            case.room = room
            case.scheduled_start = data.scheduled_start
            case.scheduled_end = data.scheduled_end
            case.status = CaseStatus.scheduled.value
            case.updated_by = request.user
            with conflicts_as_409():
                case.save()
            record(
                case,
                request.user,
                "scheduled",
                from_status=previous,
                room=str(room.external_id),
                start=data.scheduled_start.isoformat(),
                end=data.scheduled_end.isoformat(),
            )
            void_signoffs(case, request.user, "The booking changed")
        return self.respond(case)

    @action(detail=True, methods=["POST"])
    def transition(self, request, *args, **kwargs):
        self.require("can_progress_theatre_case_in_facility")
        with transaction.atomic():
            case = self.open_case(kwargs["external_id"], lock=True)
            data = specs.TransitionSpec.model_validate(request.data)
            move(case, request.user, data.status, data.reason, data.occurred_at)
        return self.respond(case)

    @action(detail=True, methods=["POST"])
    def checklists(self, request, *args, **kwargs):
        self.require("can_sign_theatre_checklist_in_facility")
        with transaction.atomic():
            case = self.open_case(kwargs["external_id"], lock=True)
            data = specs.SignChecklistSpec.model_validate(request.data)
            needed = SIGNABLE_IN[data.stage]
            if case.status != needed:
                msg = (
                    f"This stage is signed while the case is {needed.value}, "
                    f"but it is {case.status}"
                )
                raise Conflict(msg)
            if active_signoff(case, data.stage):
                raise Conflict("This stage is already signed")
            signoff = ChecklistSignoff.objects.create(
                case=case,
                stage=data.stage,
                version=VERSION,
                items=data.snapshot(),
                signed_by=request.user,
                signed_at=care_now(),
                created_by=request.user,
                updated_by=request.user,
            )
            record(case, request.user, "checklist_signed", stage=data.stage)
        return Response(specs.SignoffReadSpec.serialize(signoff).to_json())

    @action(detail=True, methods=["POST"])
    def charge(self, request, *args, **kwargs):
        """Create one billable CARE charge item from a charge item definition."""
        self.require("can_create_charge_item_in_facility")
        with transaction.atomic():
            case = self.open_case(kwargs["external_id"], lock=True)
            data = specs.ChargeSpec.model_validate(request.data)
            if case.status != CaseStatus.completed:
                raise Conflict("Only a completed case can be charged")
            if (
                case.charge_item
                and case.charge_item.status not in CHARGE_ITEM_CANCELLED_STATUS
            ):
                raise Conflict("This case is already charged")
            definition = get_object_or_404(
                ChargeItemDefinition,
                slug=data.charge_item_definition,
                facility=self.facility,
                status=ChargeItemDefinitionStatusOptions.active.value,
            )
            item = apply_charge_item_definition(
                definition,
                case.patient,
                self.facility,
                encounter=case.encounter,
                quantity=data.quantity,
            )
            item.performer_actor = case.surgeon
            item.created_by = item.updated_by = request.user
            item.save()
            case.charge_item = item
            case.updated_by = request.user
            case.save()
            record(case, request.user, "charged", charge_item=str(item.external_id))
        return self.respond(case)


class NoteViewSet(TheatreViewSet):
    database_model = TheatreNote
    pydantic_read_model = specs.NoteReadSpec

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.require("can_write_theatre_note_in_facility")

    def locked_case(self):
        return self.open_case(self.kwargs["case_external_id"], lock=True)

    def locked_note(self, case):
        return get_object_or_404(
            TheatreNote.objects.select_for_update(of=("self",)).select_related(
                "amends"
            ),
            external_id=self.kwargs["external_id"],
            case=case,
        )

    def unsigned_note(self, case, revision):
        note = self.locked_note(case)
        if note.signed_at:
            raise Conflict("A signed note cannot be changed; amend it instead")
        if note.revision != revision:
            raise Conflict("Someone else changed this note. Reload it first")
        return note

    def create(self, request, *args, **kwargs):
        with transaction.atomic():
            case = self.locked_case()
            data = specs.NoteCreateSpec.model_validate(request.data)
            if case.status not in NOTE_STATUSES[NoteKind(data.kind)]:
                raise Conflict("This note cannot be started at this stage")
            with conflicts_as_409():
                note = TheatreNote.objects.create(
                    case=case,
                    kind=data.kind.value,
                    content=specs.clean_content(data.kind, data.content),
                    created_by=request.user,
                    updated_by=request.user,
                )
            record(case, request.user, "note_started", kind=note.kind)
        return Response(self.serialize_retrieve(note))

    def update(self, request, *args, **kwargs):
        with transaction.atomic():
            case = self.locked_case()
            data = specs.NoteUpdateSpec.model_validate(request.data)
            note = self.unsigned_note(case, data.revision)
            note.content = specs.clean_content(note.kind, data.content)
            note.revision += 1
            note.updated_by = request.user
            note.save()
        return Response(self.serialize_retrieve(note))

    @action(detail=True, methods=["POST"])
    def sign(self, request, *args, **kwargs):
        with transaction.atomic():
            case = self.locked_case()
            data = specs.NoteSignSpec.model_validate(request.data)
            note = self.unsigned_note(case, data.revision)
            missing = specs.missing_to_sign(note.kind, note.content)
            if missing:
                raise ValidationError(
                    "Complete before signing: " + ", ".join(missing).replace("_", " ")
                )
            note.signed_by = request.user
            note.signed_at = care_now()
            note.updated_by = request.user
            note.save()
            record(
                case,
                request.user,
                "amendment_signed" if note.amends_id else "note_signed",
                reason=note.amendment_reason,
                kind=note.kind,
                note=str(note.external_id),
            )
        return Response(self.serialize_retrieve(note))

    @action(detail=True, methods=["POST"])
    def amend(self, request, *args, **kwargs):
        with transaction.atomic():
            case = self.locked_case()
            data = specs.NoteAmendSpec.model_validate(request.data)
            note = self.locked_note(case)
            if not note.signed_at:
                raise Conflict("Edit an unsigned note directly")
            with conflicts_as_409():
                amendment = TheatreNote.objects.create(
                    case=case,
                    kind=note.kind,
                    content=specs.clean_content(note.kind, data.content),
                    amends=note.amends or note,
                    amendment_reason=data.reason,
                    created_by=request.user,
                    updated_by=request.user,
                )
        return Response(self.serialize_retrieve(amendment))


class StockViewSet(TheatreViewSet):
    def list(self, request, *args, **kwargs):
        """What the hospital's stores hold now, for choosing what a surgery used."""
        self.require("can_progress_theatre_case_in_facility")
        rows = usable_stock(self.facility).filter(net_content__gt=0)
        places = rows.order_by("location__name").values_list(
            "location__external_id", "location__name"
        )
        locations = [{"id": str(k), "name": v} for k, v in dict(places).items()]
        if location := request.query_params.get("location"):
            rows = rows.filter(location__external_id=specs.uuid(location))
        for word in request.query_params.get("search", "").split():
            rows = rows.filter(
                Q(product__product_knowledge__name__icontains=word)
                | Q(product__batch__lot_number__icontains=word)
            )
        rows = rows.select_related(
            "location", "product__product_knowledge", "product__charge_item_definition"
        ).order_by(
            "product__product_knowledge__name",
            F("product__expiration_date").asc(nulls_last=True),
            "location__name",
        )
        return Response(
            {
                "locations": locations,
                "results": [specs.stock_json(row) for row in rows[:50]],
            }
        )


class ItemViewSet(TheatreViewSet):
    database_model = CaseItem
    pydantic_read_model = specs.ItemReadSpec

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.require("can_progress_theatre_case_in_facility")

    def create(self, request, *args, **kwargs):
        with transaction.atomic():
            case = self.open_case(kwargs["case_external_id"], lock=True)
            data = specs.ItemCreateSpec.model_validate(request.data)
            if case.status not in ITEM_STATUSES:
                raise Conflict("Items are recorded once anaesthesia has started")
            fields = data.model_dump(exclude={"stock"}) | {"kind": data.kind.value}
            if data.stock:
                fields |= take_stock(case, request.user, data)
            item = CaseItem.objects.create(
                case=case, created_by=request.user, updated_by=request.user, **fields
            )
            record(case, request.user, "item_added", item=str(item.external_id))
        return Response(self.serialize_retrieve(item))

    @action(detail=True, methods=["POST"])
    def void(self, request, *args, **kwargs):
        with transaction.atomic():
            case = self.open_case(kwargs["case_external_id"], lock=True)
            data = specs.ReasonSpec.model_validate(request.data)
            item = get_object_or_404(
                CaseItem, external_id=kwargs["external_id"], case=case
            )
            if item.voided_at:
                raise Conflict("This item is already removed")
            if item.dispense:
                return_stock(item.dispense, request.user)
            item.voided_at = care_now()
            item.voided_by = item.updated_by = request.user
            item.void_reason = data.reason
            item.save()
            record(
                case,
                request.user,
                "item_voided",
                reason=data.reason,
                item=str(item.external_id),
            )
        return Response(self.serialize_retrieve(item))
