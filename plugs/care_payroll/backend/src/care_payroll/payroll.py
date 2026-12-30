"""Reads the roster, leave and pay setup, and works out a month."""

import hashlib
import json
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from care.users.models import User
from care.utils.time_util import care_now
from care_shifts.models import Duty, Leave
from care_shifts.roster import Conflict, members, person, staff_list
from django.utils.timezone import localdate
from rest_framework.exceptions import PermissionDenied

from care_payroll.legal import Legal
from care_payroll.models import (
    Adjustment,
    Attendance,
    LeaveAllowance,
    PayLine,
    PayrollSettings,
    PayRun,
    Payslip,
    PersonLine,
    Salary,
)
from care_payroll.pay import month_days, salary_on, work_out

UNPAID = "unpaid"
# "Unpaid" has no allowance: it is always unpaid.
KINDS = ("casual", "sick", "earned", "maternity", "other")


def settings_for(facility):
    return PayrollSettings.objects.filter(facility=facility).first() or PayrollSettings(
        facility=facility
    )


def lock_payroll(facility):
    """One change to a hospital's pay at a time. Needs a transaction."""
    row, _ = PayrollSettings.objects.get_or_create(facility=facility)
    return PayrollSettings.objects.select_for_update(no_key=True, of=("self",)).get(
        pk=row.pk
    )


def live_run(facility, month):
    return (
        PayRun.objects.filter(facility=facility, month=month, reopened_at__isnull=True)
        .select_related("finalised_by")
        .first()
    )


def require_open(facility, month):
    if live_run(facility, month):
        raise Conflict("This month is already final. Reopen it first")


def published(facility):
    return Duty.objects.filter(facility=facility, published_at__isnull=False)


def attendance_of(duties):
    """{duty pk: attendance}"""
    return {
        row.duty_id: row
        for row in Attendance.objects.filter(
            duty__in=[duty.pk for duty in duties]
        ).select_related("marked_by")
    }


def draft(facility, month):
    """Everyone's pay as it stands now."""
    first, last = month_days(month)[0], month_days(month)[-1]
    salaries, users = defaultdict(list), {}
    for row in (
        Salary.objects.filter(facility=facility, start__lte=last)
        .select_related("user")
        .order_by("start")
    ):
        salaries[row.user_id].append((row.start, row.amount))
        users[row.user_id] = row.user
    duties, leave, extras = defaultdict(list), defaultdict(list), defaultdict(list)
    rows = list(published(facility).filter(day__range=(first, last)))
    marks = attendance_of(rows)
    for duty in rows:
        mark = marks.get(duty.pk)
        duties[duty.user_id].append((duty.day, mark and mark.outcome))
    for row in Leave.objects.filter(
        facility=facility, status=Leave.APPROVED, first__lte=last, last__gte=first
    ):
        leave[row.user_id].append((row.first, row.last, row.kind == UNPAID))
    for row in Adjustment.objects.filter(facility=facility, month=first).order_by("pk"):
        extras[row.user_id].append(row)
    lines = list(PayLine.objects.filter(facility=facility).order_by("direction", "pk"))
    own_lines = {
        (row.user_id, row.line_id): row
        for row in PersonLine.objects.filter(line__in=lines)
    }

    def lines_of(user):
        for line in lines:
            own = own_lines.get((user, line.pk))
            if own.applies if own else line.for_everyone:
                yield {
                    "name": line.name,
                    "direction": line.direction,
                    "is_percent": line.is_percent,
                    "value": line.value
                    if own is None or own.value is None
                    else own.value,
                    "is_taxable": line.is_taxable,
                    "is_wages": line.is_wages,
                }

    legal = Legal(facility, first, settings_for(facility))

    slips = []
    for pk, user in users.items():
        regular = list(lines_of(pk))
        result = work_out(
            first,
            salaries[pk],
            leave[pk],
            duties[pk],
            regular,
            [
                {
                    "name": e.note,
                    "direction": e.direction,
                    "amount": e.amount,
                    "is_taxable": e.is_taxable,
                }
                for e in extras[pk]
            ],
            legal.of(user, regular),
        )
        if result["days"]["employed"] or extras[pk]:
            slips.append({"user": person(user), "pk": pk, **result})
    slips.sort(key=lambda slip: (slip["user"]["name"], slip["user"]["username"]))
    # A shift on a day without a salary is not paid, so say whose it is.
    unpaid = {
        pk
        for pk, rows in duties.items()
        for day, _ in rows
        if not salary_on(salaries[pk], day)
    }
    missing = [
        person(user)["name"]
        for user in User.objects.filter(pk__in=unpaid).order_by(
            "first_name", "last_name"
        )
    ]
    return slips, missing


def stamp(slips):
    """Changes whenever any amount or day count changes."""
    return hashlib.sha256(json.dumps(slips, sort_keys=True).encode()).hexdigest()[:20]


def not_over(facility, month):
    """Why a month cannot be made final yet, or None."""
    last = month_days(month)[-1]
    if localdate() <= last:
        return "The month is not over yet"
    if (
        published(facility)
        .filter(day__range=(month, last), end__gt=care_now())
        .exists()
    ):
        return "A night shift from the last day is still running"
    return None


def finalise(facility, month, by, seen, note=""):
    """Freezes a month. Needs a transaction. `seen` is the stamp of what was shown."""
    lock_payroll(facility)
    require_open(facility, month)
    why = not_over(facility, month)
    if why:
        raise Conflict(why)
    slips, _ = draft(facility, month)
    if stamp(slips) != seen:
        raise Conflict("The numbers have changed. Look at them again")
    if not slips:
        raise Conflict("Nobody has pay in this month")
    below = [s["user"]["name"] for s in slips if Decimal(s["net"]) < 0]
    if below:
        names = ", ".join(below[:5])
        message = f"Pay is below zero for {names}"
        raise Conflict(message)
    untold = [
        s["user"]["name"]
        for s in slips
        if s.get("legal", {}).get("tax", {}).get("gaps")
    ]
    if untold:
        names = ", ".join(untold[:5])
        message = (
            f"Income tax needs the pay and tax since April for {names}. "
            "Enter them under Pay settings"
        )
        raise Conflict(message)
    unmarked = sum(s["days"]["not_marked"] for s in slips)
    if unmarked and not note:
        raise Conflict("Some shifts are not marked. Mark them, or agree to pay them")
    if by and any(s["days"]["not_marked"] and s["pk"] == by.pk for s in slips):
        raise PermissionDenied(
            "Your own shifts are not marked. Someone else must mark them first"
        )
    run = PayRun.objects.create(
        facility=facility,
        month=month,
        finalised_by=by,
        finalised_at=care_now(),
        accepted_unmarked=unmarked,
        accepted_note=note if unmarked else "",
        created_by=by,
        updated_by=by,
    )
    jobs = {row["id"]: row["jobs"] for row in staff_list(facility)}
    Payslip.objects.bulk_create(
        Payslip(
            run=run,
            user_id=slip["pk"],
            net=Decimal(slip["net"]),
            data={
                **{key: value for key, value in slip.items() if key != "pk"},
                "jobs": jobs.get(slip["user"]["id"], []),
                "hospital": facility.name,
                "address": facility.address,
            },
            created_by=by,
            updated_by=by,
        )
        for slip in slips
    )
    return run


def leave_days(rows, year):
    """{(user pk, kind): calendar days in that year}"""
    first, last = date(year, 1, 1), date(year, 12, 31)
    used = defaultdict(set)
    for row in rows:
        start, end = max(row.first, first), min(row.last, last)
        used[row.user_id, row.kind].update(
            start + timedelta(days=i) for i in range((end - start).days + 1)
        )
    return {key: len(days) for key, days in used.items()}


def balances(facility, year, users):
    """Yearly days, approved days and days left, by kind, for each user."""
    rows = Leave.objects.filter(
        facility=facility,
        user__in=users,
        status=Leave.APPROVED,
        first__lte=date(year, 12, 31),
        last__gte=date(year, 1, 1),
    )
    used = leave_days(rows, year)
    allowed = {}
    # The newest row that has started wins.
    for row in LeaveAllowance.objects.filter(
        facility=facility, year__lte=year
    ).order_by("year"):
        allowed[row.user_id, row.kind] = row.days

    def balance(user, kind):
        own = allowed.get((user.pk, kind))
        days = allowed.get((None, kind)) if own is None else own
        taken = used.get((user.pk, kind), 0)
        return {
            "kind": kind,
            "days": days,
            "own": own is not None,
            "used": taken,
            "left": None if days is None else days - taken,
        }

    return {
        "defaults": {kind: allowed.get((None, kind)) for kind in KINDS},
        "people": [
            {
                "user": person(user),
                "leave": [balance(user, kind) for kind in (*KINDS, UNPAID)],
            }
            for user in users
        ],
    }


def pay_people(facility):
    """Staff here now, and anyone who ever had a salary here."""
    here = members(facility)
    return (
        User.objects.filter(pk__in=here.values("pk"))
        | User.objects.filter(
            pk__in=Salary.objects.filter(facility=facility).values("user")
        )
    ).order_by("first_name", "last_name", "username")
