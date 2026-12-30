from datetime import timedelta
from enum import Enum


class CaseStatus(str, Enum):
    requested = "requested"
    scheduled = "scheduled"
    ready = "ready"
    anaesthesia = "anaesthesia"
    in_progress = "in_progress"
    completed = "completed"
    cancelled = "cancelled"


class Priority(str, Enum):
    elective = "elective"
    urgent = "urgent"
    emergency = "emergency"


class Laterality(str, Enum):
    left = "left"
    right = "right"
    bilateral = "bilateral"
    midline = "midline"
    not_applicable = "not_applicable"


class TeamRole(str, Enum):
    assistant_surgeon = "assistant_surgeon"
    anaesthesia_assistant = "anaesthesia_assistant"
    scrub_nurse = "scrub_nurse"
    circulating_nurse = "circulating_nurse"
    technician = "technician"
    other = "other"


class NoteKind(str, Enum):
    operation = "operation"
    anaesthesia = "anaesthesia"


class ItemKind(str, Enum):
    implant = "implant"
    consumable = "consumable"


S = CaseStatus

# requested -> scheduled is absent on purpose: only the schedule action, which
# needs a room and times, may book a slot.
TRANSITIONS = {
    S.requested: {S.cancelled},
    S.scheduled: {S.requested, S.ready, S.cancelled},
    S.ready: {S.scheduled, S.anaesthesia, S.cancelled},
    S.anaesthesia: {S.in_progress, S.cancelled},
    S.in_progress: {S.completed},
    S.completed: set(),
    S.cancelled: set(),
}

# The checklist stage that must be signed before a case may enter a status.
REQUIRED_STAGE = {
    S.ready: "preoperative",
    S.anaesthesia: "before_anaesthesia",
    S.in_progress: "before_incision",
    S.completed: "before_leaving",
}

# The only status in which each stage may be signed.
SIGNABLE_IN = {
    "preoperative": S.scheduled,
    "before_anaesthesia": S.ready,
    "before_incision": S.anaesthesia,
    "before_leaving": S.in_progress,
}

NEEDS_REASON = {
    (S.scheduled, S.requested),
    (S.ready, S.scheduled),
    *((status, S.cancelled) for status in S),
}

# Statuses that hold their room and surgeon, and those physically in the room.
BOOKED = [S.scheduled.value, S.ready.value, S.anaesthesia.value, S.in_progress.value]
IN_ROOM = [S.anaesthesia.value, S.in_progress.value]

NOTE_STATUSES = {
    NoteKind.operation: {S.in_progress, S.completed},
    NoteKind.anaesthesia: {
        S.ready,
        S.anaesthesia,
        S.in_progress,
        S.completed,
        S.cancelled,
    },
}
ITEM_STATUSES = {S.anaesthesia, S.in_progress, S.completed}

MAX_DURATION = timedelta(hours=24)
