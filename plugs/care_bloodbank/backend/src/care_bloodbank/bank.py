"""Every step that changes blood. The rules live here, not on the screen.

`Bank` locks the hospital's one settings row until the request ends, so two people
never decide about the same bag, patient or request at the same moment. A blood bank
of this size has a few steps a minute, so waiting for each other costs nothing.
"""

from datetime import datetime, time, timedelta

from care.emr.models.organization import FacilityOrganizationUser
from care.emr.resources.encounter.constants import COMPLETED_CHOICES
from care.security.models import RolePermission
from care.users.models import User
from care.utils.shortcuts import get_object_or_404
from care.utils.time_util import care_now
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils.timezone import localdate, make_aware
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError

from care_bloodbank.billing import add_charge, cancel_charge
from care_bloodbank.checks import ISSUE, RESERVE, START, PatientBlood, check
from care_bloodbank.compat import RED_CELLS_FOR, emergency_may_pass, group_findings
from care_bloodbank.constants import (
    CHECK_WINDOW,
    COMPONENTS,
    DONATION_GAP_MEN,
    DONATION_GAP_OTHERS,
    LONGEST_LIFE,
    MANDATORY_TESTS,
    PLATELETS,
    RED,
    WHOLE,
)
from care_bloodbank.models import (
    BedsideCheck,
    BloodRequest,
    CrossMatch,
    Donation,
    Donor,
    Event,
    GroupTest,
    Issue,
    Reaction,
    Sample,
    ScreeningTest,
    Setup,
    Unit,
)
from care_bloodbank.permissions import BloodbankPermissions

CLOSED = (*COMPLETED_CHOICES, "discharged")
# The bank keeps samples for 7 days (NBTC 8.11.4), so nothing older can be tested.
SAMPLE_KEPT = timedelta(days=7)
# The only ways a bag can go. Discarded is the end.
ROUTES = {
    Unit.QUARANTINE: (Unit.AVAILABLE, Unit.DISCARDED),
    Unit.AVAILABLE: (Unit.RESERVED, Unit.ISSUED, Unit.QUARANTINE, Unit.DISCARDED),
    Unit.RESERVED: (Unit.AVAILABLE, Unit.ISSUED, Unit.QUARANTINE, Unit.DISCARDED),
    Unit.ISSUED: (Unit.AVAILABLE, Unit.TRANSFUSED, Unit.RETURNED, Unit.DISCARDED),
    Unit.TRANSFUSED: (Unit.RETURNED,),
    Unit.RETURNED: (Unit.DISCARDED,),
    Unit.DISCARDED: (),
}


class Conflict(APIException):
    status_code = 409
    default_code = "conflict"
    default_detail = "This has just changed. Look at it again"


def members(facility):
    """Everyone who works here. System accounts do not."""
    return User.objects.filter(
        pk__in=FacilityOrganizationUser.objects.filter(
            organization__facility=facility, organization__deleted=False
        ).values("user"),
        is_active=True,
        deleted=False,
        is_service_account=False,
    )


def doctors(facility):
    roles = RolePermission.objects.filter(
        permission__slug=BloodbankPermissions.can_authorise_bloodbank_blood.name
    ).values("role")
    return members(facility).filter(
        pk__in=FacilityOrganizationUser.objects.filter(
            organization__facility=facility,
            organization__deleted=False,
            role__in=roles,
        ).values("user")
    )


def needed_tests(setup):
    # The law's list comes last, so an extra test can never replace one of them.
    return {**setup.extra_tests, **MANDATORY_TESTS}


def donation_gap(donor):
    return DONATION_GAP_MEN if donor.sex == "male" else DONATION_GAP_OTHERS


def last_moment(component, collected_at):
    """The latest expiry allowed: midnight at the end of the last day."""
    day = localdate(collected_at) + timedelta(days=LONGEST_LIFE[component] + 1)
    return make_aware(datetime.combine(day, time.min))


def used(request):
    """Bags given out for this request that did not come back unused."""
    return request.issues.filter(
        Q(returned_at__isnull=True) | Q(started_at__isnull=False)
    ).count()


class Bank:
    """Needs a transaction. `now` is read only after the lock."""

    def __init__(self, facility, user):
        self.facility, self.user = facility, user
        Setup.objects.get_or_create(facility=facility)
        self.setup = Setup.objects.select_for_update(no_key=True, of=("self",)).get(
            facility=facility
        )
        self.now = care_now()

    # Helpers

    def find(self, queryset, external_id):
        return get_object_or_404(queryset, external_id=external_id)

    def unit(self, external_id):
        return self.find(
            Unit.objects.filter(facility=self.facility).select_related(
                "donation", "reserved_for"
            ),
            external_id,
        )

    def request(self, external_id):
        return self.find(
            BloodRequest.objects.filter(facility=self.facility).select_related(
                "patient", "encounter", "facility"
            ),
            external_id,
        )

    def issue(self, external_id):
        return self.find(
            Issue.objects.filter(unit__facility=self.facility).select_related(
                "unit__donation",
                "unit__reserved_for",
                "request__patient",
                "request__encounter",
            ),
            external_id,
        )

    def doctor(self, external_id):
        found = doctors(self.facility).filter(external_id=external_id).first()
        if not found:
            msg = "Choose a doctor of this hospital"
            raise ValidationError(msg)
        return found

    def log(self, action, note="", **about):
        return Event.objects.create(
            facility=self.facility,
            action=action,
            note=note[:2000],
            at=self.now,
            who=self.user,
            created_by=self.user,
            updated_by=self.user,
            **about,
        )

    def save_new(self, instance, taken):
        instance.created_by = instance.updated_by = self.user
        try:
            with transaction.atomic():
                instance.save()
        except IntegrityError as error:
            raise Conflict(taken) from error
        return instance

    def move(self, unit, status, action, note="", *, request=None, **fields):
        """The only place that changes where a bag is."""
        if status not in ROUTES[unit.status]:
            msg = f"This bag is now: {unit.status}"
            raise Conflict(msg)
        unit.status = status
        unit.reserved_for = request if status == Unit.RESERVED else None
        for name, value in fields.items():
            setattr(unit, name, value)
        unit.updated_by = self.user
        unit.save()
        self.log(action, note, unit=unit, donation=unit.donation, request=request)

    def past(self, moment, what):
        if moment > self.now:
            msg = f"{what} cannot be in the future"
            raise ValidationError(msg)

    # Donors and stock

    def donate(self, donor_id, collected_at):
        """Whether this person may give blood that day. Returns the donor."""
        donor = self.find(Donor.objects.filter(facility=self.facility), donor_id)
        day = localdate(collected_at)
        if donor.deferred and (
            donor.deferred_until is None or day < donor.deferred_until
        ):
            msg = f"This donor may not give blood: {donor.deferral_reason}"
            raise Conflict(msg)
        gap = donation_gap(donor)
        if donor.last_donation and abs(day - donor.last_donation) < gap:
            msg = f"This donor needs {gap.days} days between donations"
            raise Conflict(msg)
        donor.last_donation = max(day, donor.last_donation or day)
        donor.updated_by = self.user
        donor.save()
        return donor

    def receive(self, data):
        """Adds a donation and all its bags. They wait in quarantine."""
        self.past(data.collected_at, "The collection time")
        own = data.source == Donation.OWN
        if own and not self.setup.licence:
            # Collecting blood needs a licence: Drugs Rules 1945, Part X-B, rule 122F.
            msg = "First enter this hospital's blood centre licence in the settings"
            raise Conflict(msg)
        donor = data.donor and self.donate(data.donor, data.collected_at)
        donation = self.save_new(
            Donation(
                facility=self.facility,
                number=data.number,
                source=data.source,
                source_name="" if own else data.source_name,
                licence=self.setup.licence if own else data.licence,
                reference=data.reference,
                donor=donor or None,
                collected_at=data.collected_at,
                group=data.group,
                entered_by=self.user,
            ),
            "This donation number is already in the list",
        )
        self.log("received", f"Group {donation.group}", donation=donation)
        for bag in data.bags:
            if not data.collected_at < bag.expires_at:
                msg = "The expiry must be after the collection"
                raise ValidationError(msg)
            if bag.expires_at <= self.now:
                msg = f"Bag {bag.bag_number} has already expired"
                raise ValidationError(msg)
            if bag.expires_at > last_moment(bag.component, data.collected_at):
                name, days = COMPONENTS[bag.component], LONGEST_LIFE[bag.component]
                msg = f"{name} lasts {days} days at most. Check the dates"
                raise ValidationError(msg)
            unit = self.save_new(
                Unit(
                    facility=self.facility,
                    donation=donation,
                    group=donation.group,
                    **bag.model_dump(),
                ),
                f"Bag number {bag.bag_number} is already in the list",
            )
            self.log("received", unit=unit)
        return donation

    def donation(self, external_id):
        return self.find(Donation.objects.filter(facility=self.facility), external_id)

    def correct_group(self, donation, group, reason):
        """Only while in quarantine. Someone else must still confirm it."""
        if donation.released_at or donation.reactive:
            msg = "The group can only be corrected before it is confirmed"
            raise Conflict(msg)
        note = f"{donation.group} to {group}: {reason}"
        donation.group, donation.updated_by = group, self.user
        donation.save()
        donation.units.update(group=group, updated_by=self.user)
        self.log("corrected", note, donation=donation)

    def screen(self, donation, results, *, from_label, method):
        """Saves test results. One reactive result stops every bag of the donation."""
        names = needed_tests(self.setup)
        if unknown := set(results) - set(names):
            msg = f"Unknown test: {', '.join(sorted(unknown))}"
            raise ValidationError(msg)
        if donation.released_at and not any(results.values()):
            msg = "These tests are already confirmed"
            raise Conflict(msg)
        for key, reactive in results.items():
            ScreeningTest.objects.create(
                donation=donation,
                test=key,
                reactive=reactive,
                from_label=from_label,
                method=method,
                tested_by=self.user,
                created_by=self.user,
                updated_by=self.user,
            )
        note = ", ".join(
            f"{names[key]}: {'REACTIVE' if reactive else 'non-reactive'}"
            for key, reactive in results.items()
        )
        self.log("tested", note, donation=donation)
        if any(results.values()):
            donation.reactive, donation.updated_by = True, self.user
            donation.save()
            self.defer(donation.donor)
            for unit in donation.units.filter(
                status__in=(Unit.AVAILABLE, Unit.RESERVED)
            ).order_by("pk"):
                self.move(unit, Unit.QUARANTINE, "stopped", "A test was reactive")

    def defer(self, donor):
        """Until someone of the bank has looked into it and changes this."""
        if donor and not (donor.deferred and donor.deferred_until is None):
            donor.deferred, donor.deferred_until = True, None
            donor.deferral_reason = (
                "A screening test was reactive. The blood bank doctor must decide"
            )
            donor.updated_by = self.user
            donor.save()

    def release(self, donation, group):
        """The second person confirms the tests and reads the group again."""
        if donation.reactive:
            msg = "A test was reactive. These bags can only be discarded"
            raise Conflict(msg)
        if donation.released_at:
            msg = "Someone has already confirmed this"
            raise Conflict(msg)
        handled = set(
            donation.events.filter(
                action__in=("received", "tested", "corrected")
            ).values_list("who", flat=True)
        )
        if self.user.pk in handled | {donation.entered_by_id}:
            msg = "Someone who did not enter this bag or its tests must confirm it"
            raise PermissionDenied(msg)
        done = set(donation.tests.filter(reactive=False).values_list("test", flat=True))
        missing = [
            name for key, name in needed_tests(self.setup).items() if key not in done
        ]
        if missing:
            msg = f"Results are still missing: {', '.join(missing)}"
            raise Conflict(msg)
        if group != donation.group:
            msg = (
                "Your blood group is not the same as the one entered. "
                "The bags stay in quarantine. Test the group again"
            )
            raise Conflict(msg)
        donation.released_at = self.now
        donation.released_by = donation.updated_by = self.user
        donation.save()
        self.log("confirmed", f"Group {group}", donation=donation)
        for unit in donation.units.filter(status=Unit.QUARANTINE).order_by("pk"):
            self.move(unit, Unit.AVAILABLE, "released")

    def discard(self, unit, reason):
        if unit.status == Unit.ISSUED:
            msg = "This bag was given out. Record its return first"
            raise Conflict(msg)
        if unit.status == Unit.RESERVED and unit.expires_at > self.now:
            msg = "This bag is kept for a patient. Stop keeping it first"
            raise Conflict(msg)
        self.move(unit, Unit.DISCARDED, "discarded", reason, discard_reason=reason)

    # The patient's samples

    def add_sample(self, encounter, number, collected_at, collected_by):
        self.past(collected_at, "The sample time")
        if collected_at < self.now - SAMPLE_KEPT:
            msg = "This sample is older than 7 days. Take a new one"
            raise ValidationError(msg)
        return self.save_new(
            Sample(
                facility=self.facility,
                patient=encounter.patient,
                encounter=encounter,
                number=number,
                collected_at=collected_at,
                collected_by=collected_by,
            ),
            "This sample number is already in use",
        )

    def sample(self, external_id):
        sample = self.find(
            Sample.objects.filter(facility=self.facility).select_related("patient"),
            external_id,
        )
        if sample.collected_at < self.now - SAMPLE_KEPT:
            msg = "This sample is older than 7 days. Take a new one"
            raise Conflict(msg)
        return sample

    def test_group(self, sample, group):
        if sample.group_tests.filter(
            tested_by=self.user, voided_at__isnull=True
        ).exists():
            msg = "You already tested this sample"
            raise Conflict(msg)
        return self.save_new(
            GroupTest(sample=sample, group=group, tested_by=self.user), "Try again"
        )

    def accept_group(self, test, reason):
        """For when no second sample is possible. Never settles a disagreement."""
        if test.voided_at or test.accepted_by_id:
            msg = "This result was already accepted or crossed out"
            raise Conflict(msg)
        if test.tested_by_id == self.user.pk:
            msg = "Someone else must accept your result"
            raise PermissionDenied(msg)
        test.accepted_by = test.updated_by = self.user
        test.accept_reason = reason
        test.save()

    def void(self, result, reason):
        """Crosses out a wrong result, by someone who did not enter it."""
        if result.voided_at:
            msg = "This result was already crossed out"
            raise Conflict(msg)
        if result.tested_by_id == self.user.pk:
            msg = "Someone else must cross out your result"
            raise PermissionDenied(msg)
        result.voided_at = self.now
        result.voided_by = result.updated_by = self.user
        result.void_reason = reason
        result.save()

    def cross_match(self, unit, sample, *, compatible, method):
        """Also after an emergency issue, when it must still be done (NBTC 8.19.8.4)."""
        valid_until = sample.collected_at + timedelta(hours=self.setup.crossmatch_hours)
        if valid_until <= self.now:
            msg = "This sample is too old for a cross-match. Take a new one"
            raise Conflict(msg)
        patient = sample.patient_id
        reserved = unit.reserved_for
        out = unit.issues.filter(
            request__patient=patient, returned_at__isnull=True
        ).exists()
        if not (
            unit.status == Unit.AVAILABLE
            or (reserved and reserved.patient_id == patient)
            or out
        ):
            msg = "This bag cannot be matched with this patient now"
            raise Conflict(msg)
        match = self.save_new(
            CrossMatch(
                unit=unit,
                sample=sample,
                compatible=compatible,
                method=method,
                valid_until=valid_until,
                tested_by=self.user,
            ),
            "Try again",
        )
        self.log("matched", "Matches" if compatible else "Does NOT match", unit=unit)
        if not compatible and unit.status == Unit.RESERVED:
            self.move(unit, Unit.AVAILABLE, "unreserved", "The cross-match failed")
        return match

    # Requests

    def ask(self, encounter, data):
        self.open_visit(encounter)
        if data.needed_by < self.now - timedelta(hours=1):
            msg = "The time it is needed has passed"
            raise ValidationError(msg)
        return self.save_new(
            BloodRequest(
                facility=self.facility,
                encounter=encounter,
                patient=encounter.patient,
                requested_by=self.user,
                doctor=self.doctor(data.doctor),
                **data.model_dump(exclude={"doctor", "encounter"}),
            ),
            "Try again",
        )

    def open_visit(self, encounter):
        if encounter.status in CLOSED:
            msg = "This patient's visit is closed"
            raise Conflict(msg)
        if encounter.patient.deceased_datetime:
            msg = "This patient is recorded as deceased"
            raise Conflict(msg)

    def open_request(self, request):
        if request.cancelled_at:
            msg = "This request was cancelled"
            raise Conflict(msg)
        self.open_visit(request.encounter)

    def cancel_request(self, request, reason):
        if request.cancelled_at:
            msg = "This request was already cancelled"
            raise Conflict(msg)
        request.cancelled_at = self.now
        request.cancel_reason = reason
        request.updated_by = self.user
        request.save()
        self.free(request, "The request was cancelled")

    def free(self, request, why):
        for unit in request.reserved.select_related("donation").order_by("pk"):
            self.move(unit, Unit.AVAILABLE, "unreserved", why)

    def reserve(self, request, unit):
        self.open_request(request)
        if used(request) + request.reserved.count() >= request.units:
            msg = "Enough bags are already kept for this request"
            raise Conflict(msg)
        blood = PatientBlood(self.facility, request.patient)
        found, _ = check(unit, blood, self.setup, self.now, RESERVE, request=request)
        if found:
            raise Conflict("; ".join(finding.text for finding in found))
        self.move(unit, Unit.RESERVED, "reserved", request=request)

    def unreserve(self, request, unit, reason):
        if unit.reserved_for_id != request.pk:
            msg = "This bag is not kept for this request"
            raise Conflict(msg)
        self.move(unit, Unit.AVAILABLE, "unreserved", reason)

    # Giving blood out

    def rh_negative_in_stock(self, unit, blood):
        """A bag that would spare this patient Rh positive blood, if there is one."""
        group = blood.group or "O-"
        for other in (
            Unit.objects.filter(
                facility=self.facility,
                component=unit.component,
                status=Unit.AVAILABLE,
                expires_at__gt=self.now,
                group__in=RED_CELLS_FOR[group],
            )
            .exclude(pk=unit.pk)
            .order_by("expires_at")
        ):
            blocks, _ = group_findings(other.component, other.group, group)
            bad = any(not m.compatible for m in blood.matches[other.pk])
            if not blocks and not bad:
                return other
        return None

    def give_out(self, request, unit, data):
        self.open_request(request)
        if data.bag_number != unit.bag_number:
            msg = "The number on the bag is not the number of this bag"
            raise Conflict(msg)
        if used(request) >= request.units:
            msg = "All bags of this request were already given out"
            raise Conflict(msg)
        if data.red_cells_seen and unit.component != PLATELETS:
            msg = "Visible red cells are only asked for platelets"
            raise ValidationError(msg)
        blood = PatientBlood(self.facility, request.patient)
        found, warnings = check(
            unit,
            blood,
            self.setup,
            self.now,
            ISSUE,
            request=request,
            red_cells_seen=data.red_cells_seen,
        )
        emergency = data.emergency
        rh_positive = bool(emergency and emergency.accept_rh_positive)
        passed = [
            finding
            for finding in found
            if emergency
            and emergency_may_pass(
                finding,
                unit.component,
                unit.group,
                rh_positive_accepted=rh_positive,
                red_cells_seen=data.red_cells_seen,
            )
        ]
        if stops := [finding.text for finding in found if finding not in passed]:
            raise Conflict("; ".join(stops))
        if emergency and not passed:
            msg = "Nothing is missing, so this does not need an emergency"
            raise Conflict(msg)
        if not emergency and unit.reserved_for_id != request.pk:
            msg = "First keep this bag for the request"
            raise Conflict(msg)
        red_cells = unit.component in (RED, WHOLE)
        if (
            red_cells
            and unit.group.endswith("+")
            and any(finding.code in ("rh", "group_unknown") for finding in passed)
            and (better := self.rh_negative_in_stock(unit, blood))
        ):
            msg = f"Rh negative blood is in stock: use bag {better.bag_number}"
            raise Conflict(msg)
        issue = self.save_new(
            Issue(
                unit=unit,
                request=request,
                crossmatch=blood.good_match(unit, self.now),
                issued_at=self.now,
                issued_by=self.user,
                taken_by=data.taken_by,
                red_cells_seen=data.red_cells_seen,
                warnings=warnings,
                emergency=bool(emergency),
                emergency_reason=emergency.reason if emergency else "",
                authorised_by=self.doctor(emergency.doctor) if emergency else None,
                accepted=[finding.text for finding in passed],
                rh_positive_accepted=rh_positive,
            ),
            "This bag was already given out",
        )
        note = f"Taken by {data.taken_by}"
        if emergency:
            note = (
                f"EMERGENCY, accepted by {name_of(issue.authorised_by)}: "
                f"{emergency.reason}. {note}"
            )
        self.move(unit, Unit.ISSUED, "issued", note)
        if used(request) >= request.units:
            self.free(request, "The request is complete")
        add_charge(issue, self.user)
        return issue

    # At the bedside

    def still_safe(self, issue):
        """The rules once more, at the last moment before the patient gets it."""
        if issue.returned_at:
            msg = "This bag was returned"
            raise Conflict(msg)
        if issue.started_at:
            msg = "This transfusion has already started"
            raise Conflict(msg)
        problems = self.problems(issue)
        if problems:
            raise Conflict("STOP. " + "; ".join(problems))

    def problems(self, issue, blood=None):
        return issue_problems(
            issue,
            blood or PatientBlood(self.facility, issue.request.patient),
            self.setup,
            self.now,
        )

    def bedside_check(self, issue, bag_number):
        self.still_safe(issue)
        if bag_number != issue.unit.bag_number:
            msg = "STOP. This is not the bag for this patient. Tell the blood bank now"
            raise Conflict(msg)
        self.save_new(
            BedsideCheck(issue=issue, checked_by=self.user, checked_at=self.now),
            "Try again",
        )

    def start(self, issue):
        self.still_safe(issue)
        people = set(
            issue.checks.filter(checked_at__gt=self.now - CHECK_WINDOW).values_list(
                "checked_by", flat=True
            )
        )
        if len(people) < 2:  # noqa: PLR2004
            msg = "Two people must check the bag and the patient just before the start"
            raise Conflict(msg)
        if self.user.pk not in people:
            msg = "One of the two people who checked must start"
            raise PermissionDenied(msg)
        issue.started_at, issue.started_by = self.now, self.user
        self.save_issue(issue)
        self.log("started", unit=issue.unit)

    def save_issue(self, issue):
        issue.updated_by = self.user
        issue.save()

    def running(self, issue):
        if not issue.started_at:
            msg = "This transfusion has not started"
            raise Conflict(msg)
        if issue.ended_at:
            msg = "This transfusion has already ended"
            raise Conflict(msg)

    def end(self, issue, given_ml, note="Given"):
        self.running(issue)
        if given_ml is not None and given_ml > issue.unit.volume_ml:
            msg = "This is more than the bag holds"
            raise ValidationError(msg)
        issue.ended_at, issue.ended_by = self.now, self.user
        issue.given_ml = given_ml
        self.save_issue(issue)
        self.move(issue.unit, Unit.TRANSFUSED, "ended", note)

    def react(self, issue, data):
        """Records a reaction. Works during the transfusion and any time after it."""
        if not issue.started_at:
            msg = "This transfusion has not started"
            raise Conflict(msg)
        noticed_at = data.noticed_at or self.now
        self.past(noticed_at, "The time")
        if noticed_at < issue.started_at:
            msg = "The time is before the transfusion started"
            raise ValidationError(msg)
        stopped = data.stop and not issue.ended_at
        reaction = self.save_new(
            Reaction(
                issue=issue,
                kind=data.kind,
                noticed_at=noticed_at,
                action_taken=data.action_taken,
                stopped=stopped,
                reported_by=self.user,
            ),
            "Try again",
        )
        self.log("reaction", data.action_taken, unit=issue.unit)
        if stopped:
            self.end(issue, data.given_ml, "Stopped because of a reaction")
        return reaction

    def take_back(self, issue, data):
        """A bag comes back. Returns whether it may be used again.

        Once started it never may. Unused, it may only when it is back in time and
        every question is answered well; otherwise it is discarded at once.
        """
        if issue.returned_at:
            msg = "This bag was already returned"
            raise Conflict(msg)
        unit = issue.unit
        if issue.started_at and not issue.ended_at:
            msg = "First end or stop the transfusion"
            raise Conflict(msg)
        issue.returned_at, issue.returned_by = self.now, self.user
        issue.return_note = data.note
        self.save_issue(issue)
        if issue.started_at:
            self.move(unit, Unit.RETURNED, "returned", data.note or "After use")
            return False
        problems = []
        limit = timedelta(minutes=self.setup.return_minutes)
        if self.now - issue.issued_at > limit:
            problems.append(f"back after more than {self.setup.return_minutes} minutes")
        if not data.kept_cold:
            problems.append("the right temperature was not certain")
        if not data.unopened:
            problems.append("the bag was opened")
        if not data.looks_normal:
            problems.append("the bag did not look normal")
        if data.thawed:
            problems.append("it was thawed")
        if unit.expires_at <= self.now:
            problems.append("it has expired")
        if unit.donation.reactive:
            problems.append("a screening test was reactive")
        if problems:
            reason = f"Returned unused: {', '.join(problems)}"
            self.move(unit, Unit.DISCARDED, "discarded", reason, discard_reason=reason)
        else:
            self.move(unit, Unit.AVAILABLE, "returned", data.note)
        cancel_charge(issue, self.user)
        return not problems


def name_of(user):
    return user and (user.get_full_name() or user.username)


def issue_problems(issue, blood, setup, now):
    """What is wrong with a bag that is out, apart from what the doctor accepted."""
    unit = issue.unit
    # A finished transfusion is judged by its group and match, not by today's date.
    if issue.started_at:
        now = issue.started_at
        unit = Unit(
            pk=unit.pk,
            donation=unit.donation,
            component=unit.component,
            group=unit.group,
            expires_at=unit.expires_at,
            status=Unit.ISSUED,
        )
    found, _ = check(
        unit,
        blood,
        setup,
        now,
        START,
        request=issue.request,
        red_cells_seen=issue.red_cells_seen,
    )
    return [
        finding.text
        for finding in found
        if not (
            issue.emergency
            and emergency_may_pass(
                finding,
                unit.component,
                unit.group,
                rh_positive_accepted=issue.rh_positive_accepted,
                red_cells_seen=issue.red_cells_seen,
            )
        )
    ]
