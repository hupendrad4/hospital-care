"""Rules that change a case. Call with the case row locked, in a transaction."""

from contextlib import contextmanager

from care.utils.time_util import care_now
from django.db import IntegrityError, OperationalError, transaction
from rest_framework.exceptions import APIException, ValidationError

from care_theatre.constants import (
    NEEDS_REASON,
    REQUIRED_STAGE,
    TRANSITIONS,
    CaseStatus,
    NoteKind,
)
from care_theatre.models import CaseEvent, SurgeryCase


class Conflict(APIException):
    status_code = 409
    default_code = "conflict"
    default_detail = "This conflicts with the current state of the record"


CONSTRAINT_MESSAGES = {
    "theatre_room_no_overlap": "This room is already booked during that time",
    # Never says where: the clash may be at a facility this user cannot see.
    "theatre_surgeon_no_overlap": "The surgeon already has a case during that time",
    "theatre_one_case_in_room": "Another patient is still in this room",
    "theatre_one_active_signoff": "This stage is already signed",
    "theatre_one_primary_note": "This case already has a note of this kind",
    "theatre_one_open_amendment": "This note already has an unsigned amendment",
}
DEADLOCK = "40P01"


@contextmanager
def conflicts_as_409():
    """Turn a lost race, as reported by PostgreSQL, into a clear 409."""
    try:
        with transaction.atomic():
            yield
    except (IntegrityError, OperationalError) as exc:
        cause = exc.__cause__
        constraint = getattr(getattr(cause, "diag", None), "constraint_name", None)
        if constraint in CONSTRAINT_MESSAGES:
            raise Conflict(CONSTRAINT_MESSAGES[constraint]) from exc
        if getattr(cause, "sqlstate", None) == DEADLOCK:
            raise Conflict(
                "Someone else was booking the same slot. Refresh and try again"
            ) from exc
        raise


def record(case, user, action, *, from_status=None, reason="", **details):
    return CaseEvent.objects.create(
        case=case,
        action=action,
        from_status=case.status if from_status is None else from_status,
        to_status=case.status,
        reason=reason,
        details=details,
        created_by=user,
        updated_by=user,
    )


def active_signoff(case, stage):
    return case.signoffs.filter(
        stage=stage, voided_at__isnull=True, deleted=False
    ).first()


def void_signoffs(case, user, reason):
    rows = case.signoffs.filter(voided_at__isnull=True, deleted=False)
    stages = list(rows.values_list("stage", flat=True))
    if stages:
        rows.update(voided_at=care_now(), voided_by=user, void_reason=reason)
        record(case, user, "checklist_voided", reason=reason, stages=stages)


def check_notes_signed(case):
    needed = [NoteKind.operation.value]
    if case.anaesthetist_id:
        needed.append(NoteKind.anaesthesia.value)
    signed = set(
        case.notes.filter(deleted=False, signed_at__isnull=False).values_list(
            "kind", flat=True
        )
    )
    if missing := [kind for kind in needed if kind not in signed]:
        msg = f"Write and sign the {' and '.join(missing)} note first"
        raise Conflict(msg)


def cancel_not_started(encounter):
    """The patient has left, so a surgery that has not started will not happen."""
    with transaction.atomic():
        cases = SurgeryCase.objects.select_for_update().filter(
            encounter=encounter,
            status__in=[
                CaseStatus.requested.value,
                CaseStatus.scheduled.value,
                CaseStatus.ready.value,
            ],
        )
        for case in cases:
            move(
                case,
                encounter.updated_by,
                CaseStatus.cancelled,
                "Cancelled automatically: the patient's visit was closed",
            )


def move(case, user, target, reason="", occurred_at=None):
    current = CaseStatus(case.status)
    if target not in TRANSITIONS[current]:
        msg = f"A case cannot go from {current.value} to {target.value} this way"
        raise Conflict(msg)
    if (current, target) in NEEDS_REASON and not reason:
        raise ValidationError("Give a reason for this change")

    stage = REQUIRED_STAGE.get(target)
    signoff = None
    # ready -> scheduled goes backwards, so it has no gate.
    if stage:
        signoff = active_signoff(case, stage)
        if not signoff:
            msg = f"Sign the {stage.replace('_', ' ')} checklist first"
            raise Conflict(msg)

    if target == CaseStatus.completed:
        check_notes_signed(case)

    set_times(case, target, signoff, occurred_at)
    case.status = target.value
    if target == CaseStatus.requested:
        case.room = case.scheduled_start = case.scheduled_end = None
    case.updated_by = user
    with conflicts_as_409():
        case.save()
    record(case, user, "status_changed", from_status=current.value, reason=reason)
    if target in (CaseStatus.requested, CaseStatus.scheduled):
        void_signoffs(case, user, reason)


def set_times(case, target, signoff, occurred_at):
    field = {
        CaseStatus.anaesthesia: "anaesthesia_start",
        CaseStatus.in_progress: "actual_start",
        CaseStatus.completed: "actual_end",
    }.get(target)
    if not field:
        if occurred_at:
            raise ValidationError("This step does not record a time")
        return
    now = care_now()
    when = occurred_at or now
    if when > now:
        raise ValidationError("The recorded time cannot be in the future")
    # Surgery may end before the last checklist is signed, but must not start
    # before its own checklist.
    earliest = (
        case.actual_start if target == CaseStatus.completed else signoff.signed_at
    )
    if when < earliest:
        raise ValidationError("The recorded time is before the previous step")
    setattr(case, field, when)
