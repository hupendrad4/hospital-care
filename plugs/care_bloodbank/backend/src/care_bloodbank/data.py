"""What each screen is told. Patient and donor details only where a caller asks."""

from care_bloodbank.bank import donation_gap, issue_problems, name_of, needed_tests
from care_bloodbank.checks import (
    ISSUE,
    NEEDS_CROSSMATCH,
    bag_findings,
    blood_of,
    check,
    registered_group,
)
from care_bloodbank.constants import CHECK_WINDOW
from care_bloodbank.models import Issue, Sample


def unit_data(unit, now):
    """Safe for everyone who may see the stock: no names and no test results."""
    return {
        "id": str(unit.external_id),
        "bag_number": unit.bag_number,
        "component": unit.component,
        "group": unit.group,
        "volume_ml": unit.volume_ml,
        "expires_at": unit.expires_at,
        "storage": unit.storage,
        "status": unit.status,
        "expired": unit.expires_at <= now,
        # Says no more than this to people who may not see test results.
        "usable": not bag_findings(unit, now),
    }


def patient_line(patient):
    return {
        "id": str(patient.external_id),
        "name": patient.name,
        "year_of_birth": patient.year_of_birth
        or (patient.date_of_birth and patient.date_of_birth.year),
        "gender": patient.gender,
    }


def test_data(test):
    return {
        "id": str(test.external_id),
        "group": test.group,
        "tested_by": name_of(test.tested_by),
        "tested_by_id": str(test.tested_by.external_id),
        "tested_at": test.created_date,
        "accepted_by": name_of(test.accepted_by),
        "accept_reason": test.accept_reason,
        "void_reason": test.void_reason,
        "voided_by": name_of(test.voided_by),
    }


def match_data(match, now):
    return {
        "id": str(match.external_id),
        "bag_number": match.unit.bag_number,
        "sample": match.sample.number,
        "compatible": match.compatible,
        "method": match.method,
        "valid_until": match.valid_until,
        "too_old": match.valid_until <= now,
        "tested_by": name_of(match.tested_by),
        "tested_by_id": str(match.tested_by.external_id),
        "tested_at": match.created_date,
        "void_reason": match.void_reason,
        "voided_by": name_of(match.voided_by),
    }


def blood_data(blood, setup, now):
    """The patient's group, how sure we are, and the samples behind it."""
    samples = (
        Sample.objects.filter(facility=blood.facility, patient=blood.patient)
        .select_related("collected_by")
        .prefetch_related(
            "group_tests__tested_by",
            "group_tests__accepted_by",
            "group_tests__voided_by",
            "crossmatches__unit",
            "crossmatches__sample",
            "crossmatches__tested_by",
            "crossmatches__voided_by",
        )
        .order_by("-collected_at")[:20]
    )
    return {
        "state": blood.state,
        "group": blood.group,
        "registered": registered_group(blood.patient),
        "warnings": blood.warnings(),
        "samples": [
            {
                "id": str(sample.external_id),
                "number": sample.number,
                "collected_at": sample.collected_at,
                "collected_by": name_of(sample.collected_by),
                "tests": [test_data(test) for test in sample.group_tests.all()],
                "matches": [match_data(m, now) for m in sample.crossmatches.all()],
            }
            for sample in samples
        ],
    }


def request_rows(queryset):
    return queryset.select_related(
        "patient", "encounter__current_location", "doctor", "requested_by"
    ).prefetch_related("reserved", "issues")


def request_data(request):
    given = sum(1 for i in request.issues.all() if not i.returned_at or i.started_at)
    location = request.encounter.current_location
    return {
        "id": str(request.external_id),
        "patient": patient_line(request.patient),
        "encounter": str(request.encounter.external_id),
        "place": location.name if location else "",
        "component": request.component,
        "units": request.units,
        "urgency": request.urgency,
        "needed_by": request.needed_by,
        "reason": request.reason,
        "consent": request.consent,
        "consent_note": request.consent_note,
        "doctor": name_of(request.doctor),
        "requested_by": name_of(request.requested_by),
        "requested_at": request.created_date,
        "given": given,
        "kept": len(request.reserved.all()),
        "status": "cancelled"
        if request.cancelled_at
        else "done"
        if given >= request.units
        else "open",
        "cancel_reason": request.cancel_reason,
    }


def issue_rows(queryset=None):
    return (
        (Issue.objects.all() if queryset is None else queryset)
        .select_related(
            "unit__donation",
            "unit__reserved_for",
            "request__patient",
            "request__encounter",
            "issued_by",
            "authorised_by",
            "started_by",
            "ended_by",
            "returned_by",
        )
        .prefetch_related("checks__checked_by", "reactions__reported_by")
        .order_by("-issued_at", "-pk")
    )


def issue_data(issue, blood, setup, now, user):
    unit = issue.unit
    out = issue.returned_at is None
    return {
        "id": str(issue.external_id),
        "unit": {
            key: value for key, value in unit_data(unit, now).items() if key != "usable"
        },
        "request": str(issue.request.external_id),
        "patient": patient_line(issue.request.patient),
        "encounter": str(issue.request.encounter.external_id),
        "issued_at": issue.issued_at,
        "issued_by": name_of(issue.issued_by),
        "taken_by": issue.taken_by,
        "warnings": issue.warnings,
        "emergency": issue.emergency
        and {
            "reason": issue.emergency_reason,
            "doctor": name_of(issue.authorised_by),
            "accepted": issue.accepted,
        },
        "needs_match": issue.emergency
        and unit.component in NEEDS_CROSSMATCH
        and out
        and not blood.matches[unit.pk],
        "problems": issue_problems(issue, blood, setup, now) if out else [],
        "checks": [
            {
                "name": name_of(row.checked_by),
                "at": row.checked_at,
                "mine": row.checked_by_id == user.pk,
                "fresh": row.checked_at > now - CHECK_WINDOW,
            }
            for row in issue.checks.all()
        ],
        "started_at": issue.started_at,
        "started_by": name_of(issue.started_by),
        "ended_at": issue.ended_at,
        "ended_by": name_of(issue.ended_by),
        "given_ml": issue.given_ml,
        "returned_at": issue.returned_at,
        "returned_by": name_of(issue.returned_by),
        "return_note": issue.return_note,
        "reactions": [
            {
                "kind": row.kind,
                "noticed_at": row.noticed_at,
                "action_taken": row.action_taken,
                "stopped": row.stopped,
                "reported_by": name_of(row.reported_by),
            }
            for row in issue.reactions.all()
        ],
        "charge_problem": issue.charge_problem,
    }


def issues_data(issues, facility, setup, now, user):
    """Reads each patient's results once, however many bags they had."""
    issues = list(issues)
    known = blood_of(facility, [issue.request.patient for issue in issues])
    return [
        issue_data(issue, known[issue.request.patient_id], setup, now, user)
        for issue in issues
    ]


def choice_data(unit, request, blood, setup, now):
    """A bag as a choice for this request, with everything that speaks against it."""
    found, warnings = check(unit, blood, setup, now, ISSUE, request=request)
    good = blood.good_match(unit, now)
    return {
        **unit_data(unit, now),
        "kept": unit.reserved_for_id == request.pk,
        "stops": [{"code": f.code, "text": f.text} for f in found],
        "warnings": [w for w in warnings if w not in blood.warnings()],
        "matched_until": good and good.valid_until,
        "needs_match": unit.component in NEEDS_CROSSMATCH,
    }


def donation_data(donation, setup, user):
    tests = list(donation.tests.select_related("tested_by").order_by("pk"))
    names = needed_tests(setup)
    done = {test.test for test in tests}
    handled = {
        donation.entered_by_id,
        *donation.events.filter(
            action__in=("received", "tested", "corrected")
        ).values_list("who", flat=True),
    }
    return {
        "id": str(donation.external_id),
        "number": donation.number,
        "source": donation.source,
        "source_name": donation.source_name,
        "licence": donation.licence,
        "reference": donation.reference,
        "collected_at": donation.collected_at,
        "group": donation.group,
        "reactive": donation.reactive,
        "entered_by": name_of(donation.entered_by),
        "released_at": donation.released_at,
        "released_by": name_of(donation.released_by),
        "handled_by_you": user.pk in handled,
        "tests": [
            {
                "test": test.test,
                "name": names.get(test.test, test.test),
                "reactive": test.reactive,
                "from_label": test.from_label,
                "method": test.method,
                "tested_by": name_of(test.tested_by),
                "tested_at": test.created_date,
            }
            for test in tests
        ],
        "missing": [name for key, name in names.items() if key not in done],
    }


def event_data(event):
    return {
        "action": event.action,
        "note": event.note,
        "at": event.at,
        "who": name_of(event.who),
        "patient": event.request and event.request.patient.name,
    }


def donor_data(donor, today):
    never = donor.deferred and donor.deferred_until is None
    days = [donor.deferred_until] if donor.deferred_until else []
    if donor.last_donation:
        days.append(donor.last_donation + donation_gap(donor))
    gives_from = max(days, default=None)
    return {
        "id": str(donor.external_id),
        "name": donor.name,
        "phone": donor.phone,
        "sex": donor.sex,
        "group": donor.group,
        "last_donation": donor.last_donation,
        "deferred": donor.deferred,
        "deferred_until": donor.deferred_until,
        "deferral_reason": donor.deferral_reason,
        # The first day this person may give again. Empty with may_give false: never.
        "gives_from": None if never else gives_from,
        "may_give": not never and (gives_from is None or gives_from <= today),
    }
