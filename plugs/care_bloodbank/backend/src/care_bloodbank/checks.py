"""One place that decides if a bag may be reserved, given out or started.

The screens show these findings and the writing steps enforce them, so the two can
never disagree.
"""

from collections import defaultdict
from dataclasses import dataclass, field

from django.utils.timezone import localdate

from care_bloodbank.compat import Finding, group_findings
from care_bloodbank.constants import RED, VERY_YOUNG, WHOLE
from care_bloodbank.models import CrossMatch, GroupTest, Unit

RESERVE, ISSUE, START = "reserve", "issue", "start"
NEEDS_CROSSMATCH = (WHOLE, RED)
NONE, ONE, CONFLICT, CONFIRMED = "none", "one", "conflict", "confirmed"


def registered_group(patient):
    """CARE's registration field, such as A_negative. Only ever shown as a warning."""
    name, _, sign = (patient.blood_group or "").partition("_")
    return name + {"positive": "+", "negative": "-"}[sign] if sign else None


def group_state(tests):
    """(state, group) from results that were not crossed out.

    Two samples, taken by different people and tested by different people, must agree,
    or a second person must have accepted a single one. One result that disagrees
    undoes everything until the lab sorts it out.
    """
    if not tests:
        return NONE, None
    if len({test.group for test in tests}) > 1:
        return CONFLICT, None
    if any(test.accepted_by_id for test in tests):
        return CONFIRMED, tests[0].group
    for index, one in enumerate(tests):
        for other in tests[index + 1 :]:
            if (
                one.sample_id != other.sample_id
                and one.tested_by_id != other.tested_by_id
                and one.sample.collected_by_id != other.sample.collected_by_id
            ):
                return CONFIRMED, one.group
    return ONE, None


def good_tests(facility, patients):
    return (
        GroupTest.objects.filter(
            sample__facility=facility,
            sample__patient__in=patients,
            voided_at__isnull=True,
        )
        .select_related("sample")
        .order_by("pk")
    )


def good_matches(facility, patients):
    return (
        CrossMatch.objects.filter(
            sample__facility=facility,
            sample__patient__in=patients,
            voided_at__isnull=True,
        )
        .select_related("sample")
        .order_by("pk")
    )


@dataclass
class PatientBlood:
    """What the blood bank knows about one patient in this hospital."""

    facility: object
    patient: object
    # Given when many patients are read at once, see `blood_of`.
    tests: list | None = None
    results: list | None = None
    state: str = field(init=False)
    group: str | None = field(init=False)
    matches: dict = field(init=False)

    def __post_init__(self):
        if self.tests is None:
            self.tests = list(good_tests(self.facility, [self.patient]))
        if self.results is None:
            self.results = list(good_matches(self.facility, [self.patient]))
        self.state, self.group = group_state(self.tests)
        self.matches = defaultdict(list)
        for match in self.results:
            self.matches[match.unit_id].append(match)

    def warnings(self):
        found = []
        if self.state == CONFLICT:
            found.append(
                "The blood group results do not agree. "
                "Treat the group as unknown until the lab has sorted it out"
            )
        registered = registered_group(self.patient)
        if registered and any(test.group != registered for test in self.tests):
            found.append(
                f"Registration says {registered}, but the lab found a different group. "
                "Check that this is the right patient"
            )
        born, year = self.patient.date_of_birth, self.patient.year_of_birth
        today = localdate()
        if today - born < VERY_YOUNG if born else year == today.year:
            found.append(
                "Very young child: newborns need other rules, which this add-on "
                "does not check. Ask the blood bank doctor"
            )
        return found

    def good_match(self, unit, now):
        good = [
            m for m in self.matches[unit.pk] if m.compatible and now < m.valid_until
        ]
        return good[-1] if good else None


def blood_of(facility, patients):
    """{patient pk: PatientBlood}, with the same two queries for one or for many."""
    patients = {patient.pk: patient for patient in patients}
    tests, results = defaultdict(list), defaultdict(list)
    for test in good_tests(facility, patients):
        tests[test.sample.patient_id].append(test)
    for match in good_matches(facility, patients):
        results[match.sample.patient_id].append(match)
    return {
        pk: PatientBlood(facility, patient, tests[pk], results[pk])
        for pk, patient in patients.items()
    }


def bag_findings(unit, now):
    """Whatever the patient, a bag with any of these may not be used."""
    found = []
    if unit.donation.reactive:
        found.append(
            Finding("reactive", "Do not use: a screening test was reactive. Discard it")
        )
    # On the very moment written on the bag it has expired.
    if unit.expires_at <= now:
        found.append(Finding("expired", "This bag has expired"))
    if unit.donation.released_at is None:
        found.append(Finding("not_ready", "The screening tests are not confirmed yet"))
    return found


def check(unit, blood, setup, now, purpose, *, request=None, red_cells_seen=False):
    """(findings that stop this step, warnings that do not)."""
    found = bag_findings(unit, now)
    mine = request is not None and unit.reserved_for_id == request.pk
    if unit.status == Unit.RESERVED and not mine:
        found.append(Finding("reserved", "This bag is kept for another request"))
    elif (
        unit.status
        not in {
            RESERVE: (Unit.AVAILABLE,),
            ISSUE: (Unit.AVAILABLE, Unit.RESERVED),
            START: (Unit.ISSUED,),
        }[purpose]
    ):
        found.append(Finding("status", f"This bag is now: {unit.status}"))
    if request is not None and unit.component != request.component:
        found.append(Finding("component", "The doctor asked for something else"))
    blocks, warnings = group_findings(
        unit.component,
        unit.group,
        blood.group,
        strict_platelets=setup.strict_platelets,
        red_cells_seen=red_cells_seen,
    )
    found += blocks
    matches = blood.matches[unit.pk]
    if any(not match.compatible for match in matches):
        found.append(
            Finding("crossmatch_bad", "The cross-match says this bag does not match")
        )
    elif (
        # Again at the start: it may have been crossed out or got too old meanwhile.
        purpose in (ISSUE, START)
        and (unit.component in NEEDS_CROSSMATCH or red_cells_seen)
        and not blood.good_match(unit, now)
    ):
        text = (
            "The cross-match is too old. Take a new sample"
            if matches
            else "There is no cross-match with this patient"
        )
        found.append(Finding("crossmatch_missing", text))
    return found, [*warnings, *blood.warnings()]
