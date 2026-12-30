import datetime
from collections import Counter
from typing import Literal

from care.emr.api.viewsets.base import EMRBaseViewSet
from care.emr.models.organization import FacilityOrganizationUser
from care.emr.models.scheduling.booking import TokenBooking
from care.emr.resources.scheduling.slot.spec import CANCELLED_STATUS_CHOICES
from care.facility.models import Facility
from care.security.authorization.base import AuthorizationController
from care.utils.shortcuts import get_object_or_404
from care.utils.time_util import care_now
from django.db import IntegrityError, transaction
from django.utils.timezone import localdate
from pydantic import UUID4, BaseModel, Field, field_validator, model_validator
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from care_shifts.models import Duty, Leave, ShiftType, StaffingNeed
from care_shifts.roster import (
    Conflict,
    duties_during,
    live_leave,
    lock_people,
    members,
    person,
    place,
    places,
    staff_list,
    times,
)

WEEK = datetime.timedelta(days=6)
A_YEAR = datetime.timedelta(days=366)
COLORS = Literal["amber", "blue", "violet", "green", "rose", "slate"]


def near(day):
    if abs(day - localdate()) > A_YEAR:
        raise ValueError("Choose a day within one year of today")
    return day


class WeekSpec(BaseModel):
    """Any day of the week will do. Weeks start on Monday."""

    start: datetime.date = Field(default_factory=localdate)

    @field_validator("start")
    @classmethod
    def to_monday(cls, value):
        return near(value) - datetime.timedelta(days=value.weekday())


class DutySpec(BaseModel):
    user: UUID4
    shift: UUID4
    location: UUID4 | None = None
    days: list[datetime.date] = Field(min_length=1, max_length=31)

    @field_validator("days")
    @classmethod
    def check_days(cls, value):
        return sorted({near(day) for day in value})


class LeaveSpec(BaseModel):
    # Only for those who decide leave, for example when someone phones in sick.
    user: UUID4 | None = None
    first: datetime.date
    last: datetime.date
    kind: Literal["casual", "sick", "earned", "maternity", "unpaid", "other"]
    reason: str = Field("", max_length=500)

    @model_validator(mode="after")
    def check_days(self):
        near(self.first)
        if self.first > self.last:
            raise ValueError("The first day must not be after the last day")
        if self.last - self.first >= A_YEAR:
            raise ValueError("Choose at most one year")
        return self


class DecisionSpec(BaseModel):
    approve: bool
    note: str = Field("", max_length=500)
    # How many shifts the decider was shown and agreed to remove.
    remove_duties: int = Field(0, ge=0)


class ShiftTypeSpec(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    start_time: datetime.time
    end_time: datetime.time
    color: COLORS = "blue"

    @field_validator("name")
    @classmethod
    def trim(cls, value):
        if not value.strip():
            raise ValueError("Enter a name")
        return value.strip()


class NeedSpec(BaseModel):
    location: UUID4
    shift: UUID4
    minimum: int = Field(ge=0, le=99)


def place_data(location):
    return location and {"id": str(location.external_id), "name": location.name}


def type_data(shift):
    return {
        "id": str(shift.external_id),
        "name": shift.name,
        "start_time": shift.start_time.strftime("%H:%M"),
        "end_time": shift.end_time.strftime("%H:%M"),
        "color": shift.color,
    }


def duty_data(duty):
    return {
        "id": str(duty.external_id),
        "day": duty.day,
        "start": duty.start,
        "end": duty.end,
        "shift": str(duty.shift.external_id),
        "name": duty.shift.name,
        "color": duty.shift.color,
        "location": place_data(duty.location),
        "published": duty.published_at is not None,
    }


def leave_data(leave):
    """With the reason: only for the person and those who decide leave."""
    return {
        "id": str(leave.external_id),
        "user": person(leave.user),
        "first": leave.first,
        "last": leave.last,
        "kind": leave.kind,
        "reason": leave.reason,
        "status": leave.status,
        "decided_by": leave.decided_by and person(leave.decided_by)["name"],
        "decision_note": leave.decision_note,
    }


class ShiftsViewSet(EMRBaseViewSet):
    """Every request is scoped to, and authorized for, the facility in its URL."""

    lookup_field = "external_id"
    PERMISSIONS = {
        "view": "can_view_roster_in_facility",
        "manage": "can_manage_roster_in_facility",
        "decide": "can_decide_leave_in_facility",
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

    def require(self, key):
        if not self.may(key):
            raise PermissionDenied("You do not have permission to do this")

    def works_here(self):
        return FacilityOrganizationUser.objects.filter(
            organization__facility=self.facility, user=self.request.user
        ).exists()

    def require_member(self):
        if not self.works_here():
            raise PermissionDenied("You do not work at this hospital")

    def find(self, queryset, external_id):
        return get_object_or_404(queryset, external_id=external_id)

    def types(self):
        return ShiftType.objects.filter(facility=self.facility).order_by(
            "start_time", "name"
        )

    def duties(self):
        return Duty.objects.filter(facility=self.facility).select_related(
            "user", "shift", "location"
        )


class ConfigViewSet(ShiftsViewSet):
    def list(self, request, *args, **kwargs):
        if not self.works_here():
            self.require("view")
        return Response(
            {
                "permissions": {
                    **{key: self.may(key) for key in self.PERMISSIONS},
                    "own": self.works_here(),
                },
                "today": localdate(),
                "user": str(request.user.external_id),
            }
        )


class TodayViewSet(ShiftsViewSet):
    def list(self, request, *args, **kwargs):
        """Who should be here now by the published roster. It is not attendance."""
        self.require("view")
        now = care_now()
        today = localdate(now)
        duties = self.duties().filter(published_at__isnull=False)
        rooms = {}

        def room(location):
            key = location and location.pk
            return rooms.setdefault(
                key,
                {"location": place_data(location), "now": [], "next": [], "needs": []},
            )

        here = Counter()
        # By time, not day: last night's shift is still here at 3 in the morning.
        for duty in duties.filter(start__lte=now, end__gt=now).order_by("end", "pk"):
            room(duty.location)["now"].append(
                {**duty_data(duty), "user": person(duty.user)}
            )
            here[duty.location_id, duty.shift_id] += 1
        soon = now + datetime.timedelta(hours=12)
        for duty in duties.filter(start__gt=now, start__lte=soon).order_by(
            "start", "pk"
        ):
            room(duty.location)["next"].append(
                {**duty_data(duty), "user": person(duty.user)}
            )
        for need in StaffingNeed.objects.filter(
            shift__facility=self.facility, shift__deleted=False
        ).select_related("shift", "location"):
            for day in (today, today - datetime.timedelta(days=1)):
                start, end = times(need.shift, day)
                if start <= now < end:
                    room(need.location)["needs"].append(
                        {
                            "name": need.shift.name,
                            "minimum": need.minimum,
                            "planned": here[need.location_id, need.shift_id],
                        }
                    )
        return Response(
            {
                "now": now,
                "places": sorted(
                    rooms.values(),
                    key=lambda r: (
                        not r["location"],
                        (r["location"] or {}).get("name"),
                    ),
                ),
            }
        )


class MineViewSet(ShiftsViewSet):
    def list(self, request, *args, **kwargs):
        self.require_member()
        return Response(
            {
                "duties": [
                    duty_data(duty)
                    for duty in self.duties()
                    .filter(
                        user=request.user,
                        published_at__isnull=False,
                        end__gt=care_now(),
                    )
                    .order_by("start")[:60]
                ],
                "leave": [
                    leave_data(leave)
                    for leave in Leave.objects.filter(
                        facility=self.facility, user=request.user
                    )
                    .select_related("user", "decided_by")
                    .order_by("-first", "-pk")[:50]
                ],
            }
        )


class WeekViewSet(ShiftsViewSet):
    def week(self, data):
        return WeekSpec.model_validate(
            {"start": data["start"]} if "start" in data else {}
        ).start

    def list(self, request, *args, **kwargs):
        self.require("view")
        start = self.week(request.query_params)
        end = start + WEEK
        manage, decide = self.may("manage"), self.may("decide")
        duties = self.duties().filter(day__range=(start, end)).order_by("start", "pk")
        if not manage:
            duties = duties.filter(published_at__isnull=False)
        result = {
            "start": start,
            "today": localdate(),
            "staff": staff_list(self.facility),
            "types": [type_data(shift) for shift in self.types()],
            "places": [place_data(p) for p in places(self.facility).order_by("name")],
            "duties": [
                {**duty_data(duty), "user": person(duty.user)} for duty in duties
            ],
            # Only that someone is away. The kind and reason are private.
            "leave": [
                {
                    "user": str(leave.user.external_id),
                    "first": leave.first,
                    "last": leave.last,
                    "status": leave.status,
                }
                for leave in live_leave(self.facility, start, end)
                if manage or decide or leave.status == Leave.APPROVED
            ],
        }
        if manage:
            result["needs"] = [
                {
                    "location": str(need.location.external_id),
                    "shift": str(need.shift.external_id),
                    "minimum": need.minimum,
                }
                for need in StaffingNeed.objects.filter(
                    shift__facility=self.facility, shift__deleted=False
                ).select_related("shift", "location")
            ]
        return Response(result)

    @action(detail=False, methods=["POST"])
    def publish(self, request, *args, **kwargs):
        self.require("manage")
        start = self.week(request.data)
        count = Duty.objects.filter(
            facility=self.facility,
            day__range=(start, start + WEEK),
            published_at__isnull=True,
        ).update(published_at=care_now(), updated_by=request.user)
        return Response({"published": count})

    @action(detail=False, methods=["POST"])
    def copy(self, request, *args, **kwargs):
        """Fill this week from the week before. What is already here stays."""
        self.require("manage")
        start = self.week(request.data)
        week = datetime.timedelta(days=7)
        here = set(members(self.facility).values_list("pk", flat=True))
        wanted = [
            (duty.user, duty.shift, duty.location, duty.day + week)
            for duty in self.duties().filter(
                day__range=(start - week, start - week + WEEK), shift__deleted=False
            )
            if duty.user_id in here
        ]
        same = set(
            Duty.objects.filter(
                facility=self.facility, day__range=(start, start + WEEK)
            ).values_list("user", "shift", "day")
        )
        wanted = [w for w in wanted if (w[0].pk, w[1].pk, w[3]) not in same]
        return give(self.facility, wanted, request.user)


def give(facility, wanted, by):
    try:
        with transaction.atomic():
            added, skipped, warnings = place(facility, wanted, by)
    except IntegrityError as error:
        raise Conflict from error
    return Response({"added": len(added), "skipped": skipped, "short_rest": warnings})


class DutyViewSet(ShiftsViewSet):
    def create(self, request, *args, **kwargs):
        self.require("manage")
        data = DutySpec.model_validate(request.data)
        user = self.find(members(self.facility), data.user)
        shift = self.find(self.types(), data.shift)
        location = data.location and self.find(places(self.facility), data.location)
        return give(
            self.facility,
            [(user, shift, location, day) for day in data.days],
            request.user,
        )

    def destroy(self, request, *args, **kwargs):
        self.require("manage")
        duty = self.find(self.duties(), kwargs["external_id"])
        duty.updated_by = request.user
        duty.deleted = True
        duty.save(update_fields=["deleted", "updated_by", "modified_date"])
        return Response({})


class LeaveViewSet(ShiftsViewSet):
    def leaves(self):
        return Leave.objects.filter(facility=self.facility).select_related(
            "user", "decided_by"
        )

    def list(self, request, *args, **kwargs):
        """Waiting requests, and leave that has not ended, for those who decide."""
        self.require("decide")
        waiting = self.leaves().filter(status=Leave.REQUESTED).order_by("first", "pk")
        approved = self.leaves().filter(status=Leave.APPROVED, last__gte=localdate())
        return Response(
            {
                "waiting": [
                    {
                        **leave_data(leave),
                        "own": leave.user_id == request.user.pk,
                        "duties": [
                            duty_data(duty)
                            for duty in duties_during(leave).order_by("start")
                        ],
                        "appointments": self.appointments(leave),
                    }
                    for leave in waiting
                ],
                "approved": [
                    leave_data(leave) for leave in approved.order_by("first", "pk")
                ],
                "staff": staff_list(self.facility),
            }
        )

    def appointments(self, leave):
        """CARE keeps a doctor's appointments apart; leave does not move them."""
        return (
            TokenBooking.objects.filter(
                token_slot__resource__facility=self.facility,
                token_slot__resource__user=leave.user,
                token_slot__start_datetime__date__range=(leave.first, leave.last),
            )
            .exclude(status__in=CANCELLED_STATUS_CHOICES)
            .count()
        )

    def create(self, request, *args, **kwargs):
        data = LeaveSpec.model_validate(request.data)
        if data.user and data.user != request.user.external_id:
            self.require("decide")
            user = self.find(members(self.facility), data.user)
        else:
            self.require_member()
            user = request.user
        with transaction.atomic():
            lock_people([user])
            if (
                live_leave(self.facility, data.first, data.last)
                .filter(user=user)
                .exists()
            ):
                raise Conflict("There is already leave on some of these days")
            leave = Leave.objects.create(
                facility=self.facility,
                user=user,
                first=data.first,
                last=data.last,
                kind=data.kind,
                reason=data.reason.strip(),
                created_by=request.user,
                updated_by=request.user,
            )
        return Response(leave_data(leave))

    def locked(self, external_id):
        """The leave as it is now, with its person locked. Needs a transaction."""
        leave = self.find(self.leaves(), external_id)
        lock_people([leave.user])
        leave.refresh_from_db(fields=["status"])
        return leave

    @action(detail=True, methods=["POST"])
    def decide(self, request, *args, **kwargs):
        self.require("decide")
        data = DecisionSpec.model_validate(request.data)
        if not data.approve and not data.note.strip():
            raise ValidationError("Say why the leave is refused")
        with transaction.atomic():
            leave = self.locked(kwargs["external_id"])
            if leave.user_id == request.user.pk:
                raise PermissionDenied("Someone else must decide your own leave")
            if leave.status != Leave.REQUESTED:
                raise Conflict("This request was already answered or cancelled")
            if data.approve:
                duties = duties_during(leave)
                if duties.count() != data.remove_duties:
                    raise Conflict(
                        "The shifts on these days have changed. Look at them again"
                    )
                duties.update(deleted=True, updated_by=request.user)
            leave.status = Leave.APPROVED if data.approve else Leave.REFUSED
            leave.decided_by = leave.updated_by = request.user
            leave.decided_at = care_now()
            leave.decision_note = data.note.strip()
            leave.save()
        return Response(leave_data(leave))

    @action(detail=True, methods=["POST"])
    def cancel(self, request, *args, **kwargs):
        with transaction.atomic():
            leave = self.locked(kwargs["external_id"])
            if leave.user_id != request.user.pk:
                self.require("decide")
            if leave.status not in (Leave.REQUESTED, Leave.APPROVED):
                raise Conflict("This request was already answered or cancelled")
            if leave.last < localdate():
                raise Conflict("This leave is already over")
            leave.status = Leave.CANCELLED
            leave.updated_by = request.user
            leave.save()
        return Response(leave_data(leave))


class ShiftTypeViewSet(ShiftsViewSet):
    def save_type(self, shift):
        data = ShiftTypeSpec.model_validate(self.request.data)
        for name, value in data.model_dump().items():
            setattr(shift, name, value)
        shift.updated_by = self.request.user
        try:
            with transaction.atomic():
                shift.save()
        except IntegrityError as error:
            raise Conflict("There is already a shift with this name") from error
        return Response(type_data(shift))

    def create(self, request, *args, **kwargs):
        self.require("manage")
        return self.save_type(
            ShiftType(facility=self.facility, created_by=request.user)
        )

    def update(self, request, *args, **kwargs):
        """New times are for shifts given from now on."""
        self.require("manage")
        return self.save_type(self.find(self.types(), kwargs["external_id"]))

    def destroy(self, request, *args, **kwargs):
        """Shifts already given stay on the roster."""
        self.require("manage")
        shift = self.find(self.types(), kwargs["external_id"])
        shift.deleted = True
        shift.updated_by = request.user
        shift.save(update_fields=["deleted", "updated_by", "modified_date"])
        return Response({})


class NeedViewSet(ShiftsViewSet):
    def create(self, request, *args, **kwargs):
        self.require("manage")
        data = NeedSpec.model_validate(request.data)
        location = self.find(places(self.facility), data.location)
        shift = self.find(self.types(), data.shift)
        needs = StaffingNeed.objects.filter(location=location, shift=shift)
        if not data.minimum:
            needs.update(deleted=True, updated_by=request.user)
        else:
            StaffingNeed.objects.update_or_create(
                location=location,
                shift=shift,
                defaults={"minimum": data.minimum, "updated_by": request.user},
                create_defaults={
                    "minimum": data.minimum,
                    "created_by": request.user,
                    "updated_by": request.user,
                },
            )
        return Response({"minimum": data.minimum})
