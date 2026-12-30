import csv
import datetime

from care.emr.api.viewsets.base import EMRBaseViewSet
from care.emr.models import ChargeItemDefinition, Encounter
from care.emr.models.organization import FacilityOrganizationUser
from care.emr.resources.charge_item.spec import CHARGE_ITEM_CANCELLED_STATUS
from care.facility.models import Facility
from care.security.authorization.base import AuthorizationController
from care.utils.shortcuts import get_object_or_404
from care.utils.time_util import care_now
from care_shifts.roster import members, person, staff_list
from django.db import IntegrityError, transaction
from django.db.models import (
    Avg,
    Count,
    DurationField,
    ExpressionWrapper,
    F,
    Max,
    Q,
    Sum,
)
from django.http import HttpResponse
from django.utils.timezone import localdate, localtime
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from care_ambulance import billing, specs, trips
from care_ambulance.errors import Conflict
from care_ambulance.models import (
    ASSIGNED,
    CANCELLED,
    FINISHED,
    LIVE,
    OPEN,
    OUT,
    REQUESTED,
    STEPS,
    CrewMember,
    Trip,
    TripCrew,
    TripEvent,
    TripPrice,
    Vehicle,
    VehicleKind,
    VehicleLog,
)

# A trip booked ahead moves up this long before it is wanted or must leave.
SOON = datetime.timedelta(hours=1)
# Crew can still look at a trip for this long after it ends.
CREW_LOOK_BACK = datetime.timedelta(hours=12)
URGENCY = {"emergency": 0, "urgent": 1, "routine": 2}
KINDS = {
    "to_hospital": "Bring to hospital",
    "transfer": "Transfer to another hospital",
    "home": "Take home",
}
PAGE = 50
DIGITS_TO_SEARCH = 6


def minutes(start, end):
    return round((end - start).total_seconds() / 60) if start and end else None


def vehicle_short(vehicle):
    return vehicle and {
        "id": str(vehicle.external_id),
        "registration": vehicle.registration,
        "kind": vehicle.kind,
    }


def vehicle_data(vehicle, today):
    return {
        **vehicle_short(vehicle),
        "state": vehicle.state,
        "state_reason": vehicle.state_reason,
        "equipment": vehicle.equipment,
        "missing": vehicle.missing,
        "checked_at": vehicle.checked_at,
        "checked_by": vehicle.checked_by and trips.name_of(vehicle.checked_by),
        **{field: getattr(vehicle, field) for field in trips.PAPERS},
        "odometer": vehicle.odometer,
        "papers": trips.papers(vehicle, today),
    }


def trip_data(trip):
    """What anyone who may see the board gets. Nothing says who or where."""
    crew = {row.job: row.user for row in trip.crew.all()}
    return {
        "id": str(trip.external_id),
        "kind": trip.kind,
        "urgency": trip.urgency,
        "status": trip.status,
        "ahead": trip.ahead,
        "wanted_at": trip.wanted_at,
        "vehicle": vehicle_short(trip.vehicle),
        "driver": person(crew["driver"]) if "driver" in crew else None,
        "helper": person(crew["helper"]) if "helper" in crew else None,
        "start": trip.start,
        "until": trip.until,
        "late": trip.status in LIVE and trip.until < care_now(),
        "times": {step: getattr(trip, f"{step}_at") for step in STEPS},
        # Counted from the call, so it says nothing for a trip booked days ahead.
        "response_minutes": None
        if trip.ahead
        else minutes(trip.requested_at, trip.reached_at),
        "full": False,
    }


def private_data(trip):
    """Only for those who run the desk and the crew of this trip."""
    return {
        **trip_data(trip),
        "full": True,
        "caller_name": trip.caller_name,
        "caller_phone": trip.caller_phone,
        "patient_name": trip.patient.name if trip.patient else trip.patient_name,
        "pickup": trip.pickup,
        "drop": trip.drop,
        "reason": trip.reason,
        "linked": "visit" if trip.encounter else "patient" if trip.patient else None,
        "odometer_start": trip.odometer_start,
        "odometer_end": trip.odometer_end,
        "km": billing.km_of(trip),
        "last_reading": trip.vehicle and trip.vehicle.odometer,
        "expired_reason": trip.expired_reason,
        "needs_reason": bool(
            trip.status == ASSIGNED
            and not trip.expired_reason
            and trips.papers(trip.vehicle, localdate())["expired"]
        ),
        "cancel_reason": trip.cancel_reason,
        "cancelled_at": trip.cancelled_at,
    }


def money_data(trip):
    """`on_bill` is the only state that is about a real bill. No payment is recorded."""
    if trip.status != FINISHED:
        return {"state": None, "amount": None, "note": ""}
    if billing.is_charged(trip):
        state, amount = "on_bill", trip.charge_item.total_price
    else:
        state = "not_on_bill" if trip.encounter else "to_collect"
        amount = trip.amount
    return {
        "state": state,
        "amount": None if amount is None else f"{amount:.2f}",
        "note": billing.price_note(trip),
    }


class AmbulanceViewSet(EMRBaseViewSet):
    """Every request is scoped to, and authorized for, the facility in its URL."""

    lookup_field = "external_id"
    PERMISSIONS = {
        "view": "can_view_ambulance_in_facility",
        "run": "can_run_ambulance_desk_in_facility",
        "manage": "can_manage_ambulance_in_facility",
        "charge": "can_create_charge_item_in_facility",
    }

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.facility = get_object_or_404(
            Facility, external_id=kwargs["facility_external_id"]
        )

    def may(self, key):
        return bool(
            AuthorizationController.call(
                self.PERMISSIONS[key], self.request.user, self.facility
            )
        )

    def refuse(self):
        raise PermissionDenied("You do not have permission to do this")

    def require(self, *keys):
        """Any one of these will do."""
        if not any(self.may(key) for key in keys):
            self.refuse()

    def is_crew(self):
        user = self.request.user
        return (
            CrewMember.objects.filter(facility=self.facility, user=user).exists()
            and FacilityOrganizationUser.objects.filter(
                organization__facility=self.facility, user=user
            ).exists()
        )

    def trips(self):
        return (
            Trip.objects.filter(facility=self.facility)
            .select_related(
                "facility", "vehicle", "patient", "encounter", "charge_item"
            )
            .prefetch_related("crew__user")
        )

    def own_trips(self):
        """Trips this person is on now, or was on until a short while ago."""
        if not self.is_crew():
            return self.trips().none()
        mine = TripCrew.objects.filter(user=self.request.user).values("trip")
        recent = care_now() - CREW_LOOK_BACK
        return self.trips().filter(
            Q(status__in=LIVE)
            | Q(finished_at__gte=recent)
            | Q(cancelled_at__gte=recent),
            pk__in=mine,
        )

    def vehicles(self):
        return (
            Vehicle.objects.filter(facility=self.facility)
            .select_related("checked_by")
            .order_by("registration")
        )

    def visible_visits(self):
        return AuthorizationController.call(
            "get_filtered_encounters",
            Encounter.objects.select_related("patient"),
            self.request.user,
            self.facility,
        ).exclude(status__in=billing.WRONG_VISIT)


class ConfigViewSet(AmbulanceViewSet):
    def list(self, request, *args, **kwargs):
        own = self.is_crew()
        if not own:
            self.require(*[key for key in self.PERMISSIONS if key != "charge"])
        return Response(
            {
                "permissions": {
                    **{key: self.may(key) for key in self.PERMISSIONS},
                    "own": own,
                },
                "today": localdate(),
                "facility": self.facility.name,
                "warn_days": trips.WARN_DAYS,
            }
        )


class BoardViewSet(AmbulanceViewSet):
    def list(self, request, *args, **kwargs):
        self.require("view")
        now, desk = care_now(), self.may("run")
        waiting, ahead, active, busy = [], [], [], {}
        for trip in self.trips().filter(status__in=OPEN).order_by("wanted_at", "pk"):
            data = {
                **(private_data(trip) if desk else trip_data(trip)),
                # A booked trip starts to wait when it is wanted, not when booked.
                "waiting_since": trip.wanted_at if trip.ahead else trip.requested_at,
            }
            if trip.status in OUT:
                active.append(data)
                busy[trip.vehicle_id] = data
            elif trip.ahead and (trip.start or trip.wanted_at) > now + SOON:
                ahead.append(data)
            elif trip.status == REQUESTED:
                waiting.append(data)
            else:
                active.append(data)
        waiting.sort(key=lambda t: (URGENCY[t["urgency"]], t["waiting_since"]))
        active.sort(key=lambda t: (URGENCY[t["urgency"]], t["waiting_since"]))
        planned = {}
        for row in trips.vehicle_rows(self.vehicles()):
            if not row["out"]:
                planned.setdefault(row["vehicle"], row["start"])
        return Response(
            {
                "now": now,
                "waiting": waiting,
                "active": active,
                "ahead": ahead,
                "vehicles": [
                    {
                        **vehicle_data(vehicle, localdate()),
                        "trip": busy.get(vehicle.pk)
                        and {
                            key: busy[vehicle.pk][key]
                            for key in ("id", "status", "until", "late")
                        },
                        "next": planned.get(vehicle.pk),
                    }
                    for vehicle in self.vehicles()
                ],
            }
        )


class MineViewSet(AmbulanceViewSet):
    def list(self, request, *args, **kwargs):
        if not self.is_crew():
            self.refuse()
        rows = [private_data(trip) for trip in self.own_trips().order_by("start")]
        return Response(
            {
                "live": [row for row in rows if row["status"] in LIVE],
                "ended": [row for row in rows if row["status"] not in LIVE],
            }
        )


class TripViewSet(AmbulanceViewSet):
    """Taking calls and running trips. Crew may do the steps of their own trip."""

    def is_own(self, external_id):
        return self.own_trips().filter(external_id=external_id).exists()

    def require_desk_or_own(self):
        """Whether this person runs the desk. Others must be on this trip."""
        if self.may("run"):
            return True
        if not self.is_own(self.kwargs["external_id"]):
            self.refuse()
        return False

    def lock(self):
        return trips.lock_trip(self.facility, self.kwargs["external_id"])

    def answer(self, desk=True):
        trip = get_object_or_404(self.trips(), external_id=self.kwargs["external_id"])
        data = private_data(trip)
        if desk:
            if trip.status == FINISHED and not billing.is_charged(trip):
                # Shows a price set since then. Only adding to the bill saves it.
                billing.recalculate(trip)
            data["money"] = money_data(trip)
            data["events"] = [
                {
                    "what": event.what,
                    "note": event.note,
                    "at": event.created_date,
                    "by": event.created_by and trips.name_of(event.created_by),
                }
                for event in TripEvent.objects.filter(trip=trip)
                .select_related("created_by")
                .order_by("pk")
            ]
        return Response(data)

    def retrieve(self, request, *args, **kwargs):
        return self.answer(self.require_desk_or_own())

    def places(self, data):
        # A hospital's name may be longer than a place.
        here = self.facility.name[:500]
        return {
            "pickup": data.pickup or here,
            "drop": data.drop or here,
        }

    def create(self, request, *args, **kwargs):
        self.require("run")
        data = specs.NewCallSpec.model_validate(request.data)
        visit = data.encounter and get_object_or_404(
            self.visible_visits(), external_id=data.encounter
        )
        now = care_now()
        with transaction.atomic():
            trip = Trip.objects.create(
                facility=self.facility,
                **data.model_dump(exclude={"encounter", "wanted_at"})
                | self.places(data),
                ahead=data.wanted_at is not None,
                wanted_at=data.wanted_at or now,
                requested_at=now,
                encounter=visit or None,
                patient=visit.patient if visit else None,
                created_by=request.user,
                updated_by=request.user,
            )
            trips.note(trip, request.user, REQUESTED)
        return Response({"id": str(trip.external_id)})

    def update(self, request, *args, **kwargs):
        """Correct what the caller said. Its time only until a vehicle is assigned."""
        self.require("run")
        data = specs.CallSpec.model_validate(request.data)
        with transaction.atomic():
            trip = self.lock()
            if trip.status not in OPEN:
                raise Conflict("This trip has ended")
            before = trip.wanted_at if trip.ahead else None
            same_time = data.wanted_at == before or (
                # The screen has no seconds.
                before
                and data.wanted_at
                and abs(data.wanted_at - before) < datetime.timedelta(minutes=1)
            )
            if not same_time:
                if trip.status != REQUESTED:
                    raise Conflict(
                        "A vehicle is already assigned. Change the assignment instead"
                    )
                if data.wanted_at and data.wanted_at <= care_now():
                    raise ValidationError("Choose a time that is still to come")
                trip.ahead = data.wanted_at is not None
                trip.wanted_at = data.wanted_at or trip.requested_at
            fields = data.model_dump(exclude={"wanted_at"}) | self.places(data)
            for name, value in fields.items():
                setattr(trip, name, value)
            trips.save(trip, request.user)
            trips.note(trip, request.user, "corrected")
        return self.answer()

    @action(detail=True, methods=["GET"])
    def choices(self, request, *args, **kwargs):
        """Every vehicle and crew member, and why one cannot be used at that time."""
        self.require("run")
        params = request.query_params
        plan = specs.PlanSpec.model_validate(
            {key: params[key] for key in ("start", "until") if params.get(key)}
        )
        trip = get_object_or_404(self.trips(), external_id=kwargs["external_id"])
        day, now = localdate(plan.start), care_now()
        vehicles = list(self.vehicles())
        crew = list(
            CrewMember.objects.filter(
                facility=self.facility, user__in=members(self.facility)
            )
            .select_related("user")
            .order_by("user__first_name", "user__last_name", "user__username")
        )

        def busy(rows, key, value):
            found = trips.clashes(
                [row for row in rows if row[key] == value], plan.start, plan.until
            )
            return trips.busy_text(found) if found else None

        vehicle_rows = trips.vehicle_rows(vehicles, trip.pk)
        people_rows = trips.people_rows([member.user_id for member in crew], trip.pk)
        return Response(
            {
                "vehicles": [
                    {
                        **vehicle_data(vehicle, day),
                        "busy": busy(vehicle_rows, "vehicle", vehicle.pk),
                        "usable": vehicle.state == Vehicle.AVAILABLE
                        or plan.start > now,
                    }
                    for vehicle in vehicles
                ],
                "crew": [
                    {
                        **person(member.user),
                        "may_drive": member.may_drive,
                        "licence_expired": bool(
                            member.licence_until and member.licence_until < day
                        ),
                        "busy": busy(people_rows, "user", member.user_id),
                    }
                    for member in crew
                ],
            }
        )

    @action(detail=True, methods=["POST"])
    def assign(self, request, *args, **kwargs):
        self.require("run")
        data = specs.AssignSpec.model_validate(request.data)
        with transaction.atomic():
            trips.assign(self.lock(), self.facility, data, request.user)
        return self.answer()

    @action(detail=True, methods=["POST"])
    def step(self, request, *args, **kwargs):
        self.require_desk_or_own()
        data = specs.StepSpec.model_validate(request.data)
        with transaction.atomic():
            trip = self.lock()
            # Again under the lock: the crew may have been changed just now.
            desk = self.require_desk_or_own()
            trips.do_step(trip, self.facility, data, request.user)
        return self.answer(desk)

    @action(detail=True, methods=["POST"])
    def undo(self, request, *args, **kwargs):
        self.require("run")
        data = specs.ReasonSpec.model_validate(request.data)
        with transaction.atomic():
            trips.undo_step(self.lock(), data.reason, request.user)
        return self.answer()

    @action(detail=True, methods=["POST"])
    def until(self, request, *args, **kwargs):
        self.require("run")
        data = specs.UntilSpec.model_validate(request.data)
        with transaction.atomic():
            trips.change_until(self.lock(), data.until, request.user)
        return self.answer()

    @action(detail=True, methods=["POST"])
    def reading(self, request, *args, **kwargs):
        self.require("run")
        data = specs.ReadingSpec.model_validate(request.data)
        with transaction.atomic():
            trips.correct_reading(self.lock(), self.facility, data, request.user)
        return self.answer()

    @action(detail=True, methods=["POST"])
    def cancel(self, request, *args, **kwargs):
        self.require("run")
        data = specs.CancelSpec.model_validate(request.data)
        with transaction.atomic():
            trip = self.lock()
            if billing.is_charged(trip):
                self.require("charge")
            trips.cancel(trip, self.facility, data, request.user)
        return self.answer()

    @action(detail=True, methods=["POST"])
    def link(self, request, *args, **kwargs):
        """Say which visit this was for. Often known only after they arrive."""
        self.require("run")
        data = specs.LinkSpec.model_validate(request.data)
        with transaction.atomic():
            trip = self.lock()
            if billing.is_charged(trip):
                raise Conflict("Take the trip off the bill first")
            if trip.status == CANCELLED:
                raise Conflict("This trip is cancelled")
            visit = data.encounter and get_object_or_404(
                self.visible_visits(), external_id=data.encounter
            )
            trip.patient = visit.patient if visit else None
            trip.encounter = visit if visit and not data.patient_only else None
            if trip.price_components:
                trip.amount = billing.quote(trip)
            trips.save(trip, request.user)
            what = "linked" if visit else "unlinked"
            trips.note(trip, request.user, what)
        return self.answer()

    @action(detail=True, methods=["POST"])
    def charge(self, request, *args, **kwargs):
        self.require("run")
        self.require("charge")
        data = specs.ChargeSpec.model_validate(request.data)
        with transaction.atomic():
            trip = self.lock()
            billing.add_to_bill(trip, data.amount, request.user)
            trips.note(
                trip,
                request.user,
                "charged",
                billing.rupees(trip.charge_item.total_price),
            )
        return self.answer()

    @action(detail=True, methods=["POST"])
    def uncharge(self, request, *args, **kwargs):
        self.require("run")
        self.require("charge")
        data = specs.ReasonSpec.model_validate(request.data)
        with transaction.atomic():
            trip = self.lock()
            if not billing.take_off_bill(trip, request.user):
                raise Conflict("This trip is not on the bill")
            trips.note(trip, request.user, "uncharged", data.reason)
        return self.answer()


class VisitViewSet(AmbulanceViewSet):
    def list(self, request, *args, **kwargs):
        """Visits to this hospital by the patient's name or phone, newest first."""
        self.require("run")
        text = request.query_params.get("search", "").strip()
        if len(text) < 3:  # noqa: PLR2004
            return Response({"results": []})
        match = Q(patient__name__icontains=text)
        digits = "".join(c for c in text if c.isdigit())
        if len(digits) >= DIGITS_TO_SEARCH:
            match |= Q(patient__phone_number__endswith=digits)
        return Response(
            {
                "results": [
                    {
                        "id": str(visit.external_id),
                        "name": visit.patient.name,
                        "gender": visit.patient.gender,
                        "year_of_birth": visit.patient.year_of_birth,
                        "status": visit.status,
                        "date": visit.created_date,
                    }
                    for visit in self.visible_visits()
                    .filter(match)
                    .order_by("-pk")[:20]
                ]
            }
        )


class VehicleViewSet(AmbulanceViewSet):
    def list(self, request, *args, **kwargs):
        self.require("manage")
        return Response(
            {"results": [vehicle_data(v, localdate()) for v in self.vehicles()]}
        )

    def log(self, vehicle, what, text=""):
        user = self.request.user
        VehicleLog.objects.create(
            vehicle=vehicle, what=what, note=text, created_by=user, updated_by=user
        )

    def store(self, vehicle):
        vehicle.updated_by = self.request.user
        try:
            with transaction.atomic():
                vehicle.save()
        except IntegrityError as error:
            raise Conflict("This registration number is already in the list") from error

    def create(self, request, *args, **kwargs):
        self.require("manage")
        data = specs.VehicleSpec.model_validate(request.data)
        vehicle = Vehicle(
            facility=self.facility, created_by=request.user, **data.model_dump()
        )
        self.store(vehicle)
        return Response({"id": str(vehicle.external_id)})

    def update(self, request, *args, **kwargs):
        self.require("manage")
        data = specs.VehicleSpec.model_validate(request.data)
        with transaction.atomic():
            vehicle = trips.lock_vehicle(self.facility, kwargs["external_id"])
            if data.odometer != vehicle.odometer:
                self.check_new_reading(vehicle, data.odometer)
                self.log(vehicle, "odometer", f"{vehicle.odometer} to {data.odometer}")
            for name, value in data.model_dump().items():
                setattr(vehicle, name, value)
            vehicle.missing = [i for i in vehicle.missing if i in vehicle.equipment]
            self.store(vehicle)
        return Response({"id": str(vehicle.external_id)})

    def check_new_reading(self, vehicle, value):
        used = Trip.objects.filter(vehicle=vehicle)
        if used.filter(status__in=OUT).exists():
            raise Conflict("This vehicle is on a trip. Change its reading afterwards")
        last = used.aggregate(end=Max("odometer_end"), start=Max("odometer_start"))
        least = max(last["end"] or 0, last["start"] or 0)
        if value < least:
            msg = (
                f"A trip was recorded at {least} km. "
                "If that is wrong, correct that trip first"
            )
            raise ValidationError(msg)

    def destroy(self, request, *args, **kwargs):
        self.require("manage")
        with transaction.atomic():
            vehicle = trips.lock_vehicle(self.facility, kwargs["external_id"])
            if Trip.objects.filter(vehicle=vehicle, status__in=LIVE).exists():
                raise Conflict("This vehicle has a trip. Finish or change it first")
            vehicle.deleted = True
            self.store(vehicle)
            self.log(vehicle, "removed")
        return Response({})

    @action(detail=True, methods=["POST"])
    def state(self, request, *args, **kwargs):
        self.require("run", "manage")
        data = specs.StateSpec.model_validate(request.data)
        with transaction.atomic():
            vehicle = trips.lock_vehicle(self.facility, kwargs["external_id"])
            if Trip.objects.filter(vehicle=vehicle, status__in=OUT).exists():
                raise Conflict("This vehicle is on a trip")
            vehicle.state = data.state
            vehicle.state_reason = data.reason
            self.store(vehicle)
            self.log(vehicle, data.state, data.reason)
        return Response({})

    @action(detail=True, methods=["POST"])
    def equipment(self, request, *args, **kwargs):
        """Record a check of the equipment. Crew do this too."""
        if not self.is_crew():
            self.require("run", "manage")
        data = specs.EquipmentSpec.model_validate(request.data)
        with transaction.atomic():
            vehicle = trips.lock_vehicle(self.facility, kwargs["external_id"])
            if set(data.missing) - set(vehicle.equipment):
                raise Conflict("The equipment list has changed. Look at it again")
            vehicle.missing = data.missing
            vehicle.checked_at = care_now()
            vehicle.checked_by = request.user
            self.store(vehicle)
            text = ", ".join(data.missing)
            self.log(vehicle, "equipment", (text and f"Missing: {text}")[:2000])
        return Response({})


class CrewViewSet(AmbulanceViewSet):
    def list(self, request, *args, **kwargs):
        self.require("manage")
        today = localdate()
        crew = {
            str(member.user.external_id): member
            for member in CrewMember.objects.filter(
                facility=self.facility
            ).select_related("user")
        }
        return Response(
            {
                "staff": [
                    {
                        **staff,
                        "crew": (member := crew.get(staff["id"])) is not None,
                        "may_drive": bool(member and member.may_drive),
                        "licence_until": member and member.licence_until,
                        "licence": licence_state(member, today),
                    }
                    for staff in staff_list(self.facility)
                ]
            }
        )

    def create(self, request, *args, **kwargs):
        """Add someone, or change what is recorded about them."""
        self.require("manage")
        data = specs.CrewSpec.model_validate(request.data)
        user = get_object_or_404(members(self.facility), external_id=data.user)
        fields = {
            "may_drive": data.may_drive,
            "licence_until": data.licence_until if data.may_drive else None,
            "updated_by": request.user,
        }
        CrewMember.objects.update_or_create(
            facility=self.facility,
            user=user,
            defaults=fields,
            create_defaults={**fields, "created_by": request.user},
        )
        return Response({})

    def destroy(self, request, *args, **kwargs):
        """By the person's id."""
        self.require("manage")
        with transaction.atomic():
            member = get_object_or_404(
                CrewMember.objects.select_related("user"),
                facility=self.facility,
                user__external_id=kwargs["external_id"],
            )
            trips.lock_people([member.user])
            if TripCrew.objects.filter(
                user=member.user, live=True, trip__facility=self.facility
            ).exists():
                raise Conflict("This person has a trip. Finish or change it first")
            member.deleted = True
            member.updated_by = request.user
            member.save()
        return Response({})


def licence_state(member, today):
    if not member or not member.licence_until:
        return None
    if member.licence_until < today:
        return "expired"
    if member.licence_until <= today + datetime.timedelta(days=trips.WARN_DAYS):
        return "soon"
    return "ok"


class PriceViewSet(AmbulanceViewSet):
    def definitions(self):
        return ChargeItemDefinition.objects.filter(
            facility=self.facility, status="active"
        ).select_related("category")

    def list(self, request, *args, **kwargs):
        self.require("manage")
        prices = {
            price.kind: price
            for price in TripPrice.objects.filter(
                facility=self.facility
            ).select_related("charge_definition__category")
        }

        def describe(definition):
            base = billing.base_price(definition)
            return {
                "id": str(definition.external_id),
                "title": definition.title,
                "price": None if base is None else f"{base:.2f}",
                "taxed": billing.has_tax(definition),
                "active": definition.status == "active",
            }

        text = request.query_params.get("search", "").strip()
        found = self.definitions().filter(title__icontains=text).order_by("title")
        return Response(
            {
                "prices": [
                    {
                        "kind": kind,
                        "item": describe(price.charge_definition) if price else None,
                        "included_km": price.included_km if price else 0,
                        "per_km": f"{price.per_km:.2f}" if price else "0",
                    }
                    for kind in VehicleKind.values
                    for price in [prices.get(kind)]
                ],
                "items": [describe(definition) for definition in found[:50]],
            }
        )

    def create(self, request, *args, **kwargs):
        self.require("manage")
        data = specs.PriceSpec.model_validate(request.data)
        price = TripPrice.objects.filter(facility=self.facility, kind=data.kind).first()
        if not data.charge_definition:
            if price:
                price.updated_by = request.user
                price.deleted = True
                price.save()
            return Response({})
        definition = get_object_or_404(
            self.definitions(), external_id=data.charge_definition
        )
        if billing.base_price(definition) is None:
            raise ValidationError("This price list item has no price")
        fields = {
            "charge_definition": definition,
            "included_km": data.included_km,
            "per_km": data.per_km,
            "updated_by": request.user,
        }
        TripPrice.objects.update_or_create(
            facility=self.facility,
            kind=data.kind,
            defaults=fields,
            create_defaults={**fields, "created_by": request.user},
        )
        return Response({})


def cell(value):
    """Text a spreadsheet will not run as a formula."""
    if value is None:
        return ""
    text = str(value)
    # A sign after a space or a line break is run by some programs too.
    if text.lstrip()[:1] in ("=", "+", "-", "@") or text[:1] in ("\t", "\r", "\n"):
        return f"'{text}"
    return text


class HistoryViewSet(AmbulanceViewSet):
    """Trips that have ended, by the day they were wanted."""

    COLUMNS = (
        "Wanted",
        "Trip",
        "Urgency",
        "Result",
        "Caller",
        "Phone",
        "Patient",
        "From",
        "To",
        "Vehicle",
        "Driver",
        "Helper",
        "Call taken",
        "Assigned",
        "Left",
        "Reached patient",
        "Picked up",
        "Arrived",
        "Finished",
        "Minutes from call to patient",
        "Km",
        "Amount",
        "Bill",
        "Why cancelled",
    )
    BILL = {
        "on_bill": "On the bill",
        "not_on_bill": "Not on the bill yet",
        "to_collect": "To collect",
        None: "",
    }

    def ended(self):
        params = self.request.query_params
        data = specs.HistorySpec.model_validate(
            {k: params[k] for k in ("first", "last", "offset") if k in params}
        )
        rows = (
            self.trips()
            .filter(
                status__in=(FINISHED, CANCELLED),
                wanted_at__date__range=(data.first, data.last),
            )
            .order_by("-wanted_at", "-pk")
        )
        return data, rows

    def list(self, request, *args, **kwargs):
        self.require("run")
        data, rows = self.ended()
        return Response(
            {
                "totals": self.totals(rows),
                "results": [
                    {**private_data(trip), "money": money_data(trip)}
                    for trip in rows[data.offset : data.offset + PAGE]
                ],
                "page": PAGE,
            }
        )

    def totals(self, rows):
        done = Q(status=FINISHED)
        charged = done & (
            Q(charge_item__isnull=False)
            & ~Q(charge_item__status__in=CHARGE_ITEM_CANCELLED_STATUS)
        )
        # ~charged would drop rows without a charge item, as SQL cannot compare them.
        uncharged = done & (
            Q(charge_item__isnull=True)
            | Q(charge_item__status__in=CHARGE_ITEM_CANCELLED_STATUS)
        )
        found = rows.order_by().aggregate(
            finished=Count("pk", filter=done),
            cancelled=Count("pk", filter=Q(status=CANCELLED)),
            km=Sum(F("odometer_end") - F("odometer_start"), filter=done),
            response=Avg(
                ExpressionWrapper(
                    F("reached_at") - F("requested_at"), output_field=DurationField()
                ),
                filter=done & Q(ahead=False),
            ),
            on_bill=Sum("charge_item__total_price", filter=charged),
            not_on_bill=Sum("amount", filter=uncharged & Q(encounter__isnull=False)),
            to_collect=Sum("amount", filter=uncharged & Q(encounter__isnull=True)),
            no_price=Count("pk", filter=uncharged & Q(amount__isnull=True)),
        )
        response = found["response"]
        return {
            "count": found["finished"] + found["cancelled"],
            "finished": found["finished"],
            "cancelled": found["cancelled"],
            "km": found["km"] or 0,
            "response_minutes": response and round(response.total_seconds() / 60),
            "no_price": found["no_price"],
            **{
                key: f"{found[key] or 0:.2f}"
                for key in ("on_bill", "not_on_bill", "to_collect")
            },
        }

    @action(detail=False, methods=["GET"])
    def export(self, request, *args, **kwargs):
        self.require("run")
        data, rows = self.ended()
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        name = f"ambulance-{data.first}-to-{data.last}.csv"
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        response["Cache-Control"] = "no-store"
        # Without this mark Excel shows names in Indian languages wrongly.
        response.write("\ufeff")
        writer = csv.writer(response)
        writer.writerow(self.COLUMNS)
        for trip in rows:
            writer.writerow([cell(value) for value in self.row(trip)])
        return response

    def row(self, trip):
        data, money = private_data(trip), money_data(trip)

        def at(moment):
            return moment and f"{localtime(moment):%d %b %Y %I:%M %p}"

        return (
            at(trip.wanted_at),
            KINDS[trip.kind],
            trip.urgency.capitalize(),
            trip.status.capitalize(),
            trip.caller_name,
            trip.caller_phone,
            data["patient_name"],
            trip.pickup,
            trip.drop,
            trip.vehicle and trip.vehicle.registration,
            data["driver"] and data["driver"]["name"],
            data["helper"] and data["helper"]["name"],
            *(at(getattr(trip, f"{step}_at")) for step in STEPS),
            data["response_minutes"],
            data["km"],
            money["amount"],
            self.BILL[money["state"]],
            trip.cancel_reason,
        )
