import datetime
from decimal import Decimal
from typing import Literal

from care.emr.api.viewsets.base import EMRBaseViewSet
from care.facility.models import Facility
from care.security.authorization.base import AuthorizationController
from care.utils.shortcuts import get_object_or_404
from care.utils.time_util import care_now
from care_shifts.models import Leave
from care_shifts.roster import Conflict, lock_people, members, person, staff_list
from django.db import IntegrityError, transaction
from django.utils.timezone import localdate
from pydantic import UUID4, BaseModel, Field, field_validator, model_validator
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from care_payroll.legal import returns
from care_payroll.models import (
    Adjustment,
    Attendance,
    LeaveAllowance,
    PayLine,
    PayRun,
    Payslip,
    PersonLine,
    Salary,
)
from care_payroll.pay import month_days
from care_payroll.payroll import (
    attendance_of,
    balances,
    draft,
    finalise,
    live_run,
    lock_payroll,
    not_over,
    pay_people,
    published,
    require_open,
    settings_for,
    stamp,
)

DAY = datetime.timedelta(days=1)
A_YEAR = datetime.timedelta(days=366)
# "I am leaving" can still be pressed this long after the shift ends.
LEAVE_WITHIN = datetime.timedelta(hours=6)
MOST_ROWS = 300


def near(day):
    if abs(day - localdate()) > A_YEAR:
        raise ValueError("Choose a day within one year of today")
    return day


def words(value):
    if not value.strip():
        raise ValueError("Write a few words")
    return value.strip()


class DaySpec(BaseModel):
    day: datetime.date = Field(default_factory=localdate)

    _near = field_validator("day")(near)


class MonthSpec(BaseModel):
    """2026-12 becomes 1 December 2026."""

    month: str = Field(pattern=r"^20\d\d-(0[1-9]|1[0-2])$")

    @property
    def first(self):
        year, month = map(int, self.month.split("-"))
        return datetime.date(year, month, 1)


class YearSpec(BaseModel):
    year: int = Field(default_factory=lambda: localdate().year, ge=2000, le=2099)


class SettingsSpec(BaseModel):
    early_minutes: int = Field(ge=0, le=240)
    grace_minutes: int = Field(ge=0, le=120)


class SeenDuty(BaseModel):
    id: UUID4
    # How many steps were recorded when the page was loaded.
    version: int = Field(ge=0)


class MarkSpec(BaseModel):
    duties: list[SeenDuty] = Field(min_length=1, max_length=MOST_ROWS)
    outcome: Literal["worked", "half", "absent"]
    late: bool = False
    left_early: bool = False
    reason: str = Field(max_length=500)

    _reason = field_validator("reason")(words)

    @model_validator(mode="after")
    def check_absent(self):
        if self.outcome == Attendance.ABSENT and (self.late or self.left_early):
            raise ValueError("Someone absent cannot also be late or leave early")
        return self


class AllowanceSpec(BaseModel):
    # Empty for the hospital's default.
    user: UUID4 | None = None
    kind: Literal["casual", "sick", "earned", "maternity", "other"]
    year: int = Field(ge=2000, le=2099)
    days: int | None = Field(None, ge=0, le=366)


class SalarySpec(BaseModel):
    user: UUID4
    amount: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    start: datetime.date
    # Empty: the hospital's usual part.
    basic_percent: Decimal | None = Field(None, gt=0, le=100, decimal_places=2)

    @field_validator("start")
    @classmethod
    def check_start(cls, value):
        if value.year < 1950 or value > localdate() + A_YEAR:  # noqa: PLR2004
            raise ValueError("Choose a date not more than one year from now")
        return value


class LineSpec(BaseModel):
    name: str = Field(max_length=60)
    direction: Literal["add", "deduct"]
    is_percent: bool = False
    value: Decimal = Field(ge=0, max_digits=12, decimal_places=3)
    for_everyone: bool = False
    is_taxable: bool = True
    is_wages: bool = False

    _name = field_validator("name")(words)

    @model_validator(mode="after")
    def check(self):
        check_line_value(self.is_percent, self.value)
        if self.is_wages and not self.is_taxable:
            raise ValueError("Something that counts like basic pay is also taxed")
        return self


def check_line_value(is_percent, value):
    if is_percent and value > 100:  # noqa: PLR2004
        raise ValueError("A percent cannot be more than 100")
    if not is_percent and value != round(value, 2):
        raise ValueError("An amount has at most two decimals")


class PersonLineSpec(BaseModel):
    line: UUID4
    # Empty: back to the line's own setting.
    applies: bool | None = None
    value: Decimal | None = Field(None, ge=0, max_digits=12, decimal_places=3)


class AdjustmentSpec(MonthSpec):
    user: UUID4
    direction: Literal["add", "deduct"]
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    note: str = Field(max_length=200)
    is_taxable: bool = True

    _note = field_validator("note")(words)


class FinaliseSpec(BaseModel):
    stamp: str = Field(max_length=40)
    # Why shifts that are not marked are paid as worked.
    note: str = Field("", max_length=500)


class ReasonSpec(BaseModel):
    reason: str = Field(max_length=500)

    _reason = field_validator("reason")(words)


class PaidSpec(BaseModel):
    slips: list[UUID4] = Field(min_length=1, max_length=2000)
    on: datetime.date
    method: Literal["bank", "cash", "cheque", "upi", "other"]

    @field_validator("on")
    @classmethod
    def check_on(cls, value):
        if value > localdate():
            raise ValueError("The payment date cannot be in the future")
        return near(value)


class UndoPaidSpec(ReasonSpec):
    slip: UUID4


def attendance_state(duty, mark, now, grace):
    if mark:
        return mark.outcome
    if duty.end <= now:
        return "not_marked"
    if duty.start + grace < now:
        return "missing"
    return "due" if duty.start <= now else "later"


def version(mark):
    return len(mark.history.get("changes", [])) if mark else 0


def record(mark, by, step, now):
    """Keeps every step, so a correction never hides what was there before."""
    mark.history = {
        "changes": [
            *mark.history.get("changes", []),
            {
                "at": now.isoformat(),
                "by": person(by)["name"],
                "by_id": str(by.external_id),
                "step": step,
                "outcome": mark.outcome,
                "late": mark.late,
                "left_early": mark.left_early,
                "reason": mark.reason if step == "marked" else "",
            },
        ]
    }
    mark.updated_by = by


class PayrollViewSet(EMRBaseViewSet):
    """Every request is scoped to, and authorized for, the facility in its URL."""

    lookup_field = "external_id"
    PERMISSIONS = {
        "mark": "can_mark_attendance_in_facility",
        # care_shifts promises that only these people see what kind of leave it was.
        "leave": "can_decide_leave_in_facility",
        "view": "can_view_payroll_in_facility",
        "manage": "can_manage_payroll_in_facility",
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

    def require_pay(self):
        """Seeing pay. Whoever may change it may see it."""
        if not self.may("view"):
            self.require("manage")

    def works_here(self):
        return members(self.facility).filter(pk=self.request.user.pk).exists()

    def require_member(self):
        if not self.works_here():
            raise PermissionDenied("You do not work at this hospital")

    def not_own(self, user):
        if user.pk == self.request.user.pk:
            raise PermissionDenied("Someone else must do this for you")

    def find(self, queryset, external_id):
        return get_object_or_404(queryset, external_id=external_id)

    def month(self, value=None):
        return MonthSpec.model_validate(
            {"month": value or f"{localdate():%Y-%m}"}
        ).first

    def duties(self):
        return published(self.facility).select_related("user", "shift", "location")

    def duty_rows(self, duties, own=False):
        """Shifts with what happened on them."""
        duties = list(duties)
        marks, now = attendance_of(duties), care_now()
        rules = settings_for(self.facility)
        early = datetime.timedelta(minutes=rules.early_minutes)
        grace = datetime.timedelta(minutes=rules.grace_minutes)
        rows = []
        for duty in duties:
            mark = marks.get(duty.pk)
            row = {
                "id": str(duty.external_id),
                "user": person(duty.user),
                "day": duty.day,
                "start": duty.start,
                "end": duty.end,
                "shift": duty.shift.name,
                "location": duty.location
                and {
                    "id": str(duty.location.external_id),
                    "name": duty.location.name,
                },
                "state": attendance_state(duty, mark, now, grace),
                "late": bool(mark and mark.late),
                "left_early": bool(mark and mark.left_early),
                "arrived_at": mark and mark.arrived_at,
                "left_at": mark and mark.left_at,
                "reason": mark.reason if mark else "",
                "marked_by": person(mark.marked_by)["name"]
                if mark and mark.marked_by
                else None,
                "version": version(mark),
                "changes": mark.history.get("changes", []) if mark else [],
                "can_mark": duty.start - early <= now
                and duty.user_id != self.request.user.pk,
            }
            if own:
                row["can_arrive"] = not mark and duty.start - early <= now < duty.end
                row["can_leave"] = may_leave(duty, mark, now)
            rows.append(row)
        return rows


def may_leave(duty, mark, now):
    return bool(
        mark
        and mark.arrived_at
        and not mark.left_at
        and mark.outcome != Attendance.ABSENT
        and now < duty.end + LEAVE_WITHIN
    )


class ConfigViewSet(PayrollViewSet):
    def list(self, request, *args, **kwargs):
        permissions = {
            **{key: self.may(key) for key in self.PERMISSIONS},
            "own": self.works_here(),
        }
        if not any(permissions.values()):
            raise PermissionDenied("You do not have permission to do this")
        rules = settings_for(self.facility)
        return Response(
            {
                "permissions": permissions,
                "today": localdate(),
                "user": str(request.user.external_id),
                "hospital": self.facility.name,
                "early_minutes": rules.early_minutes,
                "grace_minutes": rules.grace_minutes,
            }
        )


class MineViewSet(PayrollViewSet):
    def list(self, request, *args, **kwargs):
        """My shift now, my month so far, and my leave. Pay is under payslips."""
        self.require_member()
        month = self.month(request.query_params.get("month"))
        now = care_now()
        mine = self.duties().filter(user=request.user)
        # By time, not day: a night shift ends on the next day.
        soon = mine.filter(
            end__gt=now - LEAVE_WITHIN, start__lte=now + datetime.timedelta(hours=16)
        ).order_by("start")
        return Response(
            {
                "now": [
                    row
                    for row in self.duty_rows(soon, own=True)
                    if row["can_arrive"] or row["can_leave"] or row["end"] > now
                ],
                "month": f"{month:%Y-%m}",
                "days": self.duty_rows(
                    mine.filter(
                        day__range=(month, month_days(month)[-1]), start__lte=now
                    ).order_by("-start")
                ),
                "year": month.year,
                "leave": balances(self.facility, month.year, [request.user])["people"][
                    0
                ]["leave"],
            }
        )


class AttendanceViewSet(PayrollViewSet):
    def list(self, request, *args, **kwargs):
        """One day by ward. Today also has last night's shifts that are still on."""
        self.require("mark")
        data = (
            {"day": request.query_params["day"]}
            if "day" in request.query_params
            else {}
        )
        day = DaySpec.model_validate(data).day
        duties = self.duties().filter(day=day)
        if day == localdate():
            duties |= self.duties().filter(day=day - DAY, end__gt=care_now())
        rows = self.duty_rows(duties.order_by("start", "user__first_name", "pk"))
        away = (
            Leave.objects.filter(
                facility=self.facility,
                status=Leave.APPROVED,
                first__lte=day,
                last__gte=day,
            )
            .select_related("user")
            .order_by("user__first_name", "pk")
        )
        return Response(
            {
                "day": day,
                "now": care_now(),
                "duties": rows,
                # Only that they are away. The kind and reason are private.
                "on_leave": [person(leave.user) for leave in away],
            }
        )

    @action(detail=False, methods=["GET"])
    def unmarked(self, request, *args, **kwargs):
        """Shifts of one month that are over and nobody has marked."""
        self.require("mark")
        month = self.month(request.query_params.get("month"))
        duties = (
            self.duties()
            .filter(day__range=(month, month_days(month)[-1]), end__lte=care_now())
            .exclude(
                pk__in=Attendance.objects.filter(
                    duty__facility=self.facility,
                    duty__day__range=(month, month_days(month)[-1]),
                ).values("duty")
            )
            .order_by("start", "pk")
        )
        return Response(
            {
                "month": f"{month:%Y-%m}",
                "total": duties.count(),
                "duties": self.duty_rows(duties[:MOST_ROWS]),
            }
        )

    @action(detail=False, methods=["POST"])
    def rules(self, request, *args, **kwargs):
        self.require("mark")
        data = SettingsSpec.model_validate(request.data)
        with transaction.atomic():
            row = lock_payroll(self.facility)
            row.early_minutes = data.early_minutes
            row.grace_minutes = data.grace_minutes
            row.updated_by = request.user
            row.save()
        return Response(data.model_dump())

    @action(detail=False, methods=["POST"])
    def mark(self, request, *args, **kwargs):
        self.require("mark")
        data = MarkSpec.model_validate(request.data)
        seen = {duty.id: duty.version for duty in data.duties}
        wanted = self.duties().filter(external_id__in=seen)
        early = datetime.timedelta(minutes=settings_for(self.facility).early_minutes)
        now = care_now()
        with transaction.atomic():
            lock_people([duty.user for duty in wanted])
            duties = list(wanted.all())
            if len(duties) != len(seen):
                raise Conflict("One of these shifts is no longer on the roster")
            marks = attendance_of(duties)
            for duty in duties:
                self.not_own(duty.user)
                if now < duty.start - early:
                    raise ValidationError("This shift has not started yet")
                if version(marks.get(duty.pk)) != seen[duty.external_id]:
                    raise Conflict(
                        "Someone has just changed this attendance. Look at it again"
                    )
            for duty in duties:
                mark = marks.get(duty.pk) or Attendance(
                    duty=duty, created_by=request.user
                )
                mark.outcome = data.outcome
                mark.late, mark.left_early = data.late, data.left_early
                mark.reason = data.reason
                mark.marked_by, mark.marked_at = request.user, now
                record(mark, request.user, "marked", now)
                mark.save()
        return Response({"marked": len(duties)})

    def own_duty(self):
        """My shift and its mark, with me locked. Needs a transaction."""
        self.require_member()
        lock_people([self.request.user])
        duty = self.find(
            self.duties().filter(user=self.request.user), self.kwargs["external_id"]
        )
        return duty, attendance_of([duty]).get(duty.pk)

    @action(detail=True, methods=["POST"])
    def arrive(self, request, *args, **kwargs):
        now, rules = care_now(), settings_for(self.facility)
        with transaction.atomic():
            duty, mark = self.own_duty()
            if mark:
                raise Conflict("This shift is already marked")
            if now < duty.start - datetime.timedelta(minutes=rules.early_minutes):
                message = (
                    f"You can do this from {rules.early_minutes} minutes before "
                    "the shift starts"
                )
                raise ValidationError(message)
            if now >= duty.end:
                raise ValidationError("This shift is over. Ask a manager to mark it")
            mark = Attendance(
                duty=duty,
                arrived_at=now,
                late=now > duty.start + datetime.timedelta(minutes=rules.grace_minutes),
                created_by=request.user,
            )
            record(mark, request.user, "arrived", now)
            mark.save()
        return Response({"late": mark.late})

    @action(detail=True, methods=["POST"])
    def leave(self, request, *args, **kwargs):
        now, rules = care_now(), settings_for(self.facility)
        with transaction.atomic():
            duty, mark = self.own_duty()
            if not mark or not mark.arrived_at:
                raise ValidationError("Press I have arrived first, or ask a manager")
            if mark.left_at:
                raise Conflict("You have already left this shift")
            if not may_leave(duty, mark, now):
                raise ValidationError("It is too late to do this. Ask a manager")
            mark.left_at = now
            # A manager's decision stays as it is.
            if not mark.marked_by_id:
                mark.left_early = now < duty.end - datetime.timedelta(
                    minutes=rules.grace_minutes
                )
            record(mark, request.user, "left", now)
            mark.save()
        return Response({"left_early": mark.left_early})


class BalanceViewSet(PayrollViewSet):
    def list(self, request, *args, **kwargs):
        self.require("leave")
        data = (
            {"year": request.query_params["year"]}
            if "year" in request.query_params
            else {}
        )
        year = YearSpec.model_validate(data).year
        users = list(
            members(self.facility).order_by("first_name", "last_name", "username")
        )
        return Response({"year": year, **balances(self.facility, year, users)})

    def create(self, request, *args, **kwargs):
        """From this year on, until another row for a later year."""
        self.require("leave")
        data = AllowanceSpec.model_validate(request.data)
        user = data.user and self.find(members(self.facility), data.user)
        if user:
            self.not_own(user)
        with transaction.atomic():
            lock_payroll(self.facility)
            LeaveAllowance.objects.update_or_create(
                facility=self.facility,
                user=user,
                kind=data.kind,
                year=data.year,
                defaults={"days": data.days, "updated_by": request.user},
                create_defaults={
                    "days": data.days,
                    "created_by": request.user,
                    "updated_by": request.user,
                },
            )
        return Response({"days": data.days})


def line_data(line):
    return {
        "id": str(line.external_id),
        "name": line.name,
        "direction": line.direction,
        "is_percent": line.is_percent,
        "value": f"{line.value.normalize():f}",
        "for_everyone": line.for_everyone,
        "is_taxable": line.is_taxable,
        "is_wages": line.is_wages,
    }


class PeopleViewSet(PayrollViewSet):
    def list(self, request, *args, **kwargs):
        """Salaries with their history, and which lines each person has."""
        self.require_pay()
        users = list(pay_people(self.facility))
        jobs = {row["id"]: row["jobs"] for row in staff_list(self.facility)}
        lines = list(PayLine.objects.filter(facility=self.facility).order_by("pk"))
        salaries, own = {}, {}
        for row in (
            Salary.objects.filter(facility=self.facility)
            .select_related("created_by")
            .order_by("-start")
        ):
            salaries.setdefault(row.user_id, []).append(
                {
                    "id": str(row.external_id),
                    "amount": f"{row.amount:.2f}",
                    "start": row.start,
                    "basic_percent": row.basic_percent
                    and f"{row.basic_percent.normalize():f}",
                    "by": row.created_by and person(row.created_by)["name"],
                    "at": row.created_date,
                }
            )
        for row in PersonLine.objects.filter(line__in=lines).select_related("line"):
            own.setdefault(row.user_id, {})[str(row.line.external_id)] = {
                "applies": row.applies,
                "value": None if row.value is None else f"{row.value.normalize():f}",
            }
        return Response(
            {
                "lines": [line_data(line) for line in lines],
                "people": [
                    {
                        **person(user),
                        "here": str(user.external_id) in jobs,
                        "jobs": jobs.get(str(user.external_id), []),
                        "salaries": salaries.get(user.pk, []),
                        "lines": own.get(user.pk, {}),
                    }
                    for user in users
                ],
            }
        )

    @action(detail=True, methods=["POST"])
    def line(self, request, *args, **kwargs):
        self.require("manage")
        data = PersonLineSpec.model_validate(request.data)
        user = self.find(pay_people(self.facility), kwargs["external_id"])
        self.not_own(user)
        with transaction.atomic():
            lock_payroll(self.facility)
            line = self.find(PayLine.objects.filter(facility=self.facility), data.line)
            if data.value is not None:
                try:
                    check_line_value(line.is_percent, data.value)
                except ValueError as error:
                    raise ValidationError(str(error)) from error
            PersonLine.objects.filter(line=line, user=user).update(
                deleted=True, updated_by=request.user, modified_date=care_now()
            )
            if data.applies is not None:
                PersonLine.objects.create(
                    line=line,
                    user=user,
                    applies=data.applies,
                    value=data.value if data.applies else None,
                    created_by=request.user,
                    updated_by=request.user,
                )
        return Response({})


class SalaryViewSet(PayrollViewSet):
    def create(self, request, *args, **kwargs):
        """A new row from a date. The same date replaces the row, keeping the old one."""
        self.require("manage")
        data = SalarySpec.model_validate(request.data)
        user = self.find(pay_people(self.facility), data.user)
        self.not_own(user)
        with transaction.atomic():
            lock_payroll(self.facility)
            Salary.objects.filter(
                facility=self.facility, user=user, start=data.start
            ).update(deleted=True, updated_by=request.user, modified_date=care_now())
            Salary.objects.create(
                facility=self.facility,
                user=user,
                amount=data.amount,
                start=data.start,
                basic_percent=data.basic_percent,
                created_by=request.user,
                updated_by=request.user,
            )
        return Response({})

    def destroy(self, request, *args, **kwargs):
        self.require("manage")
        with transaction.atomic():
            lock_payroll(self.facility)
            row = self.find(
                Salary.objects.filter(facility=self.facility).select_related("user"),
                kwargs["external_id"],
            )
            self.not_own(row.user)
            row.deleted = True
            row.updated_by = request.user
            row.save(update_fields=["deleted", "updated_by", "modified_date"])
        return Response({})


class LineViewSet(PayrollViewSet):
    def lines(self):
        return PayLine.objects.filter(facility=self.facility)

    def save_line(self, line):
        data = LineSpec.model_validate(self.request.data)
        for name, value in data.model_dump().items():
            setattr(line, name, value)
        line.updated_by = self.request.user
        try:
            with transaction.atomic():
                line.save()
        except IntegrityError as error:
            raise Conflict("There is already a line with this name") from error
        return Response(line_data(line))

    def create(self, request, *args, **kwargs):
        self.require("manage")
        with transaction.atomic():
            lock_payroll(self.facility)
            return self.save_line(
                PayLine(facility=self.facility, created_by=request.user)
            )

    def update(self, request, *args, **kwargs):
        self.require("manage")
        with transaction.atomic():
            lock_payroll(self.facility)
            line = self.find(self.lines(), kwargs["external_id"])
            was = line.is_percent
            response = self.save_line(line)
            # 500 rupees must not turn into 500 percent.
            if was != line.is_percent:
                PersonLine.objects.filter(line=line, value__isnull=False).update(
                    value=None, updated_by=request.user, modified_date=care_now()
                )
            return response

    def destroy(self, request, *args, **kwargs):
        """Final months keep their copy."""
        self.require("manage")
        with transaction.atomic():
            lock_payroll(self.facility)
            line = self.find(self.lines(), kwargs["external_id"])
            line.deleted = True
            line.updated_by = request.user
            line.save(update_fields=["deleted", "updated_by", "modified_date"])
        return Response({})


class AdjustmentViewSet(PayrollViewSet):
    def create(self, request, *args, **kwargs):
        self.require("manage")
        data = AdjustmentSpec.model_validate(request.data)
        user = self.find(pay_people(self.facility), data.user)
        self.not_own(user)
        with transaction.atomic():
            lock_payroll(self.facility)
            require_open(self.facility, data.first)
            # Someone never given a salary is not in the month at all.
            if not Salary.objects.filter(
                facility=self.facility,
                user=user,
                start__lte=month_days(data.first)[-1],
            ).exists():
                raise ValidationError("Enter a salary for this person first")
            row = Adjustment.objects.create(
                facility=self.facility,
                user=user,
                month=data.first,
                direction=data.direction,
                amount=data.amount,
                note=data.note,
                is_taxable=data.is_taxable,
                created_by=request.user,
                updated_by=request.user,
            )
        return Response({"id": str(row.external_id)})

    def destroy(self, request, *args, **kwargs):
        self.require("manage")
        with transaction.atomic():
            lock_payroll(self.facility)
            row = self.find(
                Adjustment.objects.filter(facility=self.facility).select_related(
                    "user"
                ),
                kwargs["external_id"],
            )
            self.not_own(row.user)
            require_open(self.facility, row.month)
            row.deleted = True
            row.updated_by = request.user
            row.save(update_fields=["deleted", "updated_by", "modified_date"])
        return Response({})


def slip_data(slip):
    run = slip.run
    return {
        "id": str(slip.external_id),
        "month": f"{run.month:%Y-%m}",
        "finalised_at": run.finalised_at,
        **slip.data,
        "paid_on": slip.paid_on,
        "paid_method": slip.paid_method,
    }


def name_of(user):
    return user and person(user)["name"]


class MonthViewSet(PayrollViewSet):
    """The id in these addresses is the month, such as 2026-12."""

    def retrieve(self, request, *args, **kwargs):
        self.require_pay()
        month = self.month(kwargs["external_id"])
        run = live_run(self.facility, month)
        result = {
            "month": f"{month:%Y-%m}",
            "final": None,
            "earlier": [
                {
                    "final_by": name_of(old.finalised_by),
                    "final_at": old.finalised_at,
                    "reopened_by": name_of(old.reopened_by),
                    "reopened_at": old.reopened_at,
                    "reason": old.reopen_reason,
                }
                for old in PayRun.objects.filter(
                    facility=self.facility, month=month, reopened_at__isnull=False
                )
                .select_related("finalised_by", "reopened_by")
                .order_by("-reopened_at")[:20]
            ],
        }
        if run:
            slips = [
                slip_data(slip)
                for slip in run.slips.select_related("run").order_by("pk")
            ]
            result |= {
                "final": {
                    "by": name_of(run.finalised_by),
                    "at": run.finalised_at,
                    "unmarked": run.accepted_unmarked,
                    "note": run.accepted_note,
                },
                "slips": slips,
            }
        else:
            slips, missing = draft(self.facility, month)
            result |= {
                "slips": [
                    {key: value for key, value in slip.items() if key != "pk"}
                    for slip in slips
                ],
                "stamp": stamp(slips),
                "without_salary": missing,
                "not_yet": not_over(self.facility, month),
                "adjustments": [
                    {
                        "id": str(row.external_id),
                        "user": person(row.user),
                        "direction": row.direction,
                        "amount": f"{row.amount:.2f}",
                        "note": row.note,
                        "is_taxable": row.is_taxable,
                        "by": name_of(row.created_by),
                    }
                    for row in Adjustment.objects.filter(
                        facility=self.facility, month=month
                    )
                    .select_related("user", "created_by")
                    .order_by("pk")
                ],
            }
        result["net"] = f"{sum((Decimal(s['net']) for s in slips), Decimal(0)):.2f}"
        return Response(result)

    @action(detail=True, methods=["POST"])
    def finalise(self, request, *args, **kwargs):
        self.require("manage")
        month = self.month(kwargs["external_id"])
        data = FinaliseSpec.model_validate(request.data)
        try:
            with transaction.atomic():
                finalise(
                    self.facility, month, request.user, data.stamp, data.note.strip()
                )
        except IntegrityError as error:
            raise Conflict("This month is already final") from error
        return Response({})

    def locked_run(self):
        """The final month, locked. Needs a transaction."""
        month = self.month(self.kwargs["external_id"])
        lock_payroll(self.facility)
        run = live_run(self.facility, month)
        if not run:
            raise Conflict("This month is not final")
        return run

    @action(detail=True, methods=["GET"])
    def returns(self, request, *args, **kwargs):
        """What goes to the PF, ESI and tax offices and the bank. Has private numbers."""
        self.require("manage")
        run = live_run(self.facility, self.month(kwargs["external_id"]))
        if not run:
            raise Conflict("Make this month final first")
        return Response(returns(run, settings_for(self.facility)))

    @action(detail=True, methods=["POST"])
    def reopen(self, request, *args, **kwargs):
        """The old payslips are kept but no longer shown to staff."""
        self.require("manage")
        data = ReasonSpec.model_validate(request.data)
        with transaction.atomic():
            run = self.locked_run()
            if run.slips.filter(paid_on__isnull=False).exists():
                raise Conflict("Some people are marked as paid. Take that back first")
            run.reopened_by = run.updated_by = request.user
            run.reopened_at = care_now()
            run.reopen_reason = data.reason
            run.save()
        return Response({})

    @action(detail=True, methods=["POST"])
    def paid(self, request, *args, **kwargs):
        self.require("manage")
        data = PaidSpec.model_validate(request.data)
        wanted = set(data.slips)
        with transaction.atomic():
            run = self.locked_run()
            count = run.slips.filter(
                external_id__in=wanted, paid_on__isnull=True
            ).update(
                paid_on=data.on,
                paid_method=data.method,
                paid_by=request.user,
                updated_by=request.user,
                modified_date=care_now(),
            )
            if count != len(wanted):
                raise Conflict("Someone here was already marked as paid")
        return Response({"paid": count})

    @action(detail=True, methods=["POST"])
    def unpaid(self, request, *args, **kwargs):
        """Takes back a payment entered by mistake, and keeps what was there."""
        self.require("manage")
        data = UndoPaidSpec.model_validate(request.data)
        with transaction.atomic():
            run = self.locked_run()
            slip = self.find(run.slips.select_related("paid_by"), data.slip)
            if not slip.paid_on:
                raise Conflict("This is not marked as paid")
            slip.history = {
                "payments": [
                    *slip.history.get("payments", []),
                    {
                        "on": str(slip.paid_on),
                        "method": slip.paid_method,
                        "by": name_of(slip.paid_by),
                        "undone_by": name_of(request.user),
                        "undone_at": care_now().isoformat(),
                        "reason": data.reason,
                    },
                ]
            }
            slip.paid_on, slip.paid_method, slip.paid_by = None, "", None
            slip.updated_by = request.user
            slip.save()
        return Response({})


class PayslipViewSet(PayrollViewSet):
    """My own final payslips. Pay staff use the month."""

    def list(self, request, *args, **kwargs):
        self.require_member()
        slips = (
            Payslip.objects.filter(
                run__facility=self.facility,
                run__reopened_at__isnull=True,
                user=request.user,
            )
            .select_related("run")
            .order_by("-run__month")[:36]
        )
        return Response({"slips": [slip_data(slip) for slip in slips]})

    def retrieve(self, request, *args, **kwargs):
        slips = Payslip.objects.filter(
            run__facility=self.facility, run__reopened_at__isnull=True
        ).select_related("run")
        if not (self.may("view") or self.may("manage")):
            slips = slips.filter(user=request.user)
        return Response(slip_data(self.find(slips, kwargs["external_id"])))
