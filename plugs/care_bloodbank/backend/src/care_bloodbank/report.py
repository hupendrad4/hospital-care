"""What happened between two dates, for the screen and as a file for a spreadsheet."""

import csv
import io
from datetime import datetime, time, timedelta

from django.db.models import Count, Q
from django.utils.timezone import localtime, make_aware

from care_bloodbank.bank import name_of
from care_bloodbank.constants import COMPONENTS, REACTIONS
from care_bloodbank.data import issue_rows
from care_bloodbank.models import Event, Issue, Reaction, Unit

STAMP = "%d %b %Y %I:%M %p"


def safe_cell(value):
    """A spreadsheet runs a cell that starts with one of these, so make it text."""
    text = "" if value is None else str(value)
    return f"'{text}" if text.lstrip().startswith(("=", "+", "-", "@")) else text


def to_csv(rows):
    out = io.StringIO()
    csv.writer(out).writerows([safe_cell(cell) for cell in row] for row in rows)
    return out.getvalue()


def stamp(moment):
    return localtime(moment).strftime(STAMP) if moment else ""


def window(start, end):
    return (
        make_aware(datetime.combine(start, time.min)),
        make_aware(datetime.combine(end + timedelta(days=1), time.min)),
    )


def summary(facility, start, end):
    since, until = window(start, end)
    issues = Issue.objects.filter(
        unit__facility=facility, issued_at__gte=since, issued_at__lt=until
    )
    received = Unit.objects.filter(
        facility=facility, created_date__gte=since, created_date__lt=until
    )
    discarded = Event.objects.filter(
        facility=facility, action="discarded", at__gte=since, at__lt=until
    )

    def count(rows, name="component"):
        return dict(rows.order_by().values_list(name).annotate(Count("pk")))

    given = count(issues, "unit__component")
    started = count(issues.filter(started_at__isnull=False), "unit__component")
    emergency = count(issues.filter(emergency=True), "unit__component")
    back = count(
        issues.filter(returned_at__isnull=False, started_at__isnull=True),
        "unit__component",
    )
    came, gone = count(received), count(discarded, "unit__component")
    return {
        "components": [
            {
                "component": key,
                "received": came.get(key, 0),
                "issued": given.get(key, 0),
                "emergency": emergency.get(key, 0),
                "transfused": started.get(key, 0),
                "returned": back.get(key, 0),
                "discarded": gone.get(key, 0),
            }
            for key in COMPONENTS
        ],
        "discards": [
            {"reason": reason, "count": number}
            for reason, number in discarded.values_list("note")
            .annotate(number=Count("pk"))
            .order_by("-number", "note")[:50]
        ],
        "reactions": count(
            Reaction.objects.filter(
                issue__unit__facility=facility,
                noticed_at__gte=since,
                noticed_at__lt=until,
            ),
            "kind",
        ),
    }


def issue_register(facility, start, end):
    """One line for each bag given out: from the bag to the patient.

    The columns follow the issue register in Drugs Rules 1945, Schedule F Part XII-B,
    item L (3), where this add-on has them. It does not replace that register.
    """
    since, until = window(start, end)
    rows = issue_rows(
        Issue.objects.filter(
            unit__facility=facility, issued_at__gte=since, issued_at__lt=until
        ).select_related("request__doctor", "crossmatch__tested_by")
    ).order_by("issued_at", "pk")
    yield (
        "Given out", "Bag number", "Donation number", "Kind", "Group", "Volume (ml)",
        "Blood centre", "Patient", "Year of birth", "Doctor", "Why", "Cross-match",
        "Cross-match by", "Emergency", "Given out by", "Taken by", "Started", "Ended",
        "Given (ml)", "Reactions", "Returned", "Return note",
    )  # fmt: skip
    for issue in rows:
        unit, patient, match = issue.unit, issue.request.patient, issue.crossmatch
        yield (
            stamp(issue.issued_at), unit.bag_number, unit.donation.number,
            COMPONENTS[unit.component], unit.group, unit.volume_ml,
            unit.donation.source_name or "This hospital", patient.name,
            patient.year_of_birth, name_of(issue.request.doctor), issue.request.reason,
            "Matches" if match else "None", name_of(match.tested_by) if match else "",
            issue.emergency_reason, name_of(issue.issued_by), issue.taken_by,
            stamp(issue.started_at), stamp(issue.ended_at), issue.given_ml,
            "; ".join(REACTIONS[row.kind] for row in issue.reactions.all()),
            stamp(issue.returned_at), issue.return_note,
        )  # fmt: skip


def bag_register(facility, start, end):
    """One line for each bag received, and where it is now."""
    since, until = window(start, end)
    yield (
        "Received", "Bag number", "Donation number", "Kind", "Group", "Volume (ml)",
        "Collected", "Expires", "Blood centre", "Licence", "Reference", "Tests",
        "Confirmed by", "Now", "Why discarded",
    )  # fmt: skip
    for unit in (
        Unit.objects.filter(
            Q(created_date__gte=since) & Q(created_date__lt=until), facility=facility
        )
        .select_related("donation__released_by")
        .order_by("created_date", "pk")
    ):
        donation = unit.donation
        tests = (
            "Reactive"
            if donation.reactive
            else "Non-reactive"
            if donation.released_at
            else "Not confirmed"
        )
        yield (
            stamp(unit.created_date), unit.bag_number, donation.number,
            COMPONENTS[unit.component], unit.group, unit.volume_ml,
            stamp(donation.collected_at), stamp(unit.expires_at),
            donation.source_name or "This hospital", donation.licence,
            donation.reference, tests, name_of(donation.released_by), unit.status,
            unit.discard_reason,
        )  # fmt: skip
