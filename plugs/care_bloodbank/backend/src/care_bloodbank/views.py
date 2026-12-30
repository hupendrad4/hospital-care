from datetime import timedelta

from care.emr.api.viewsets.base import EMRBaseViewSet
from care.emr.models import ChargeItemDefinition, Encounter
from care.facility.models import Facility
from care.security.authorization.base import AuthorizationController
from care.utils.shortcuts import get_object_or_404
from care.utils.time_util import care_now
from django.db.models import Count, F, Q
from django.utils.text import slugify
from django.utils.timezone import localdate
from pydantic import BaseModel
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from care_bloodbank import data, report, specs
from care_bloodbank.bank import Bank, doctors, members, name_of
from care_bloodbank.checks import PatientBlood
from care_bloodbank.constants import (
    COMPONENTS,
    CROSSMATCH_HOURS_MOST,
    MANDATORY_TESTS,
    RETURN_MINUTES,
)
from care_bloodbank.models import (
    BloodRequest,
    CrossMatch,
    Donor,
    GroupTest,
    Issue,
    Price,
    Setup,
    Unit,
)

MOST = 200


class BloodbankViewSet(EMRBaseViewSet):
    """Every request is scoped to, and authorized for, the facility in its URL."""

    lookup_field = "external_id"
    PERMISSIONS = {
        "view": "can_view_bloodbank_in_facility",
        "manage": "can_manage_bloodbank_units_in_facility",
        "confirm": "can_confirm_bloodbank_checks_in_facility",
        "request": "can_request_bloodbank_blood_in_facility",
        "give": "can_give_bloodbank_blood_in_facility",
        "setup": "can_setup_bloodbank_in_facility",
    }

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        self.facility = get_object_or_404(
            Facility, external_id=kwargs["facility_external_id"]
        )

    def may(self, *keys):
        return any(
            AuthorizationController.call(
                self.PERMISSIONS[key], self.request.user, self.facility
            )
            for key in keys
        )

    def require(self, *keys):
        """One of these is enough."""
        if not self.may(*keys):
            msg = "You do not have permission to do this"
            raise PermissionDenied(msg)

    def works_in_bank(self):
        return self.may("manage", "confirm")

    def visit(self, external_id):
        return get_object_or_404(
            Encounter.objects.filter(facility=self.facility).select_related("patient"),
            external_id=external_id,
        )

    def require_visit(self, encounter, *keys):
        """Being a nurse here must not open every patient's record."""
        self.require(*keys)
        if not AuthorizationController.call(
            "can_view_encounter_clinical_data", self.request.user, encounter
        ):
            msg = "You do not have access to this patient's visit"
            raise PermissionDenied(msg)

    def setup_row(self):
        """For reading. Only `Bank` locks it."""
        return Setup.objects.filter(facility=self.facility).first() or Setup(
            facility=self.facility
        )

    def bank(self):
        return Bank(self.facility, self.request.user)

    def body(self, spec):
        return spec.model_validate(self.request.data)

    def units(self):
        return Unit.objects.filter(facility=self.facility).select_related("donation")

    def reactive(self):
        """Bags in the building that must be taken out and discarded."""
        return self.units().filter(
            status__in=(Unit.QUARANTINE, Unit.AVAILABLE, Unit.RESERVED, Unit.RETURNED),
            donation__reactive=True,
        )


class ConfigViewSet(BloodbankViewSet):
    def list(self, request, *args, **kwargs):
        self.require(*self.PERMISSIONS)
        setup = self.setup_row()
        return Response(
            {
                "permissions": {key: self.may(key) for key in self.PERMISSIONS},
                "today": localdate(),
                "now": care_now(),
                "user": str(request.user.external_id),
                "tests": {**setup.extra_tests, **MANDATORY_TESTS},
                "collects": bool(setup.licence),
                "strict_platelets": setup.strict_platelets,
                "crossmatch_hours": setup.crossmatch_hours,
                "return_minutes": setup.return_minutes,
            }
        )


class PeopleViewSet(BloodbankViewSet):
    def list(self, request, *args, **kwargs):
        """Names to choose from: who orders, and who took a sample."""
        self.require("manage", "request", "give")

        def names(users):
            return [
                {"id": str(user.external_id), "name": name_of(user)}
                for user in users.order_by("first_name", "last_name", "username")
            ]

        return Response(
            {
                "doctors": names(doctors(self.facility)),
                "staff": names(members(self.facility)),
            }
        )


class SettingsViewSet(BloodbankViewSet):
    def list(self, request, *args, **kwargs):
        self.require("setup")
        setup = self.setup_row()
        prices = {
            price.component: str(price.definition.external_id)
            for price in Price.objects.filter(facility=self.facility).select_related(
                "definition"
            )
        }
        return Response(
            {
                "licence": setup.licence,
                "crossmatch_hours": setup.crossmatch_hours,
                "return_minutes": setup.return_minutes,
                "expiring_days": setup.expiring_days,
                "strict_platelets": setup.strict_platelets,
                "extra_tests": list(setup.extra_tests.values()),
                "mandatory_tests": list(MANDATORY_TESTS.values()),
                "low_levels": setup.low_levels,
                "prices": prices,
                "most": {
                    "crossmatch_hours": CROSSMATCH_HOURS_MOST,
                    "return_minutes": RETURN_MINUTES,
                },
                "definitions": [
                    {"id": str(external_id), "title": title}
                    for external_id, title in ChargeItemDefinition.objects.filter(
                        facility=self.facility, status="active"
                    )
                    .order_by("title")
                    .values_list("external_id", "title")[:1000]
                ],
            }
        )

    def create(self, request, *args, **kwargs):
        self.require("setup")
        body = self.body(specs.SetupSpec)
        bank = self.bank()
        setup = bank.setup
        before = {
            name: getattr(setup, name)
            for name in (
                "licence",
                "crossmatch_hours",
                "return_minutes",
                "expiring_days",
                "strict_platelets",
                "extra_tests",
                "low_levels",
            )
        }
        extra = {f"x-{slugify(name)[:50]}": name for name in body.extra_tests}
        if len(extra) != len(body.extra_tests) or "x-" in extra:
            msg = "Give each extra test its own name"
            raise ValidationError(msg)
        for name in before:
            value = extra if name == "extra_tests" else getattr(body, name)
            setattr(setup, name, value)
        setup.low_levels = {
            component: {group: least for group, least in groups.items() if least}
            for component, groups in body.low_levels.items()
        }
        setup.updated_by = request.user
        setup.save()
        for component in COMPONENTS:
            self.save_price(component, body.prices.get(component))
        changes = [
            f"{name}: {old} to {getattr(setup, name)}"
            for name, old in before.items()
            if old != getattr(setup, name)
        ]
        bank.log("settings", "; ".join(changes) or "Prices")
        return Response({})

    def save_price(self, component, definition_id):
        prices = Price.objects.filter(facility=self.facility, component=component)
        if definition_id is None:
            prices.update(deleted=True, updated_by=self.request.user)
            return
        definition = get_object_or_404(
            ChargeItemDefinition.objects.filter(facility=self.facility),
            external_id=definition_id,
        )
        Price.objects.update_or_create(
            facility=self.facility,
            component=component,
            defaults={"definition": definition, "updated_by": self.request.user},
        )


class StockViewSet(BloodbankViewSet):
    def list(self, request, *args, **kwargs):
        """How many bags can be used now. Expired bags never count."""
        self.require("view", "manage", "confirm")
        now, setup = care_now(), self.setup_row()
        soon = now + timedelta(days=setup.expiring_days)
        live = self.units().filter(expires_at__gt=now)
        ready = live.filter(status=Unit.AVAILABLE)

        def counts(rows):
            return {
                (component, group): number
                for component, group, number in rows.order_by()
                .values_list("component", "group")
                .annotate(Count("pk"))
            }

        free = counts(ready)
        return Response(
            {
                "now": now,
                "expiring_days": setup.expiring_days,
                "free": [
                    {"component": component, "group": group, "count": number}
                    for (component, group), number in free.items()
                ],
                "kept": [
                    {"component": component, "group": group, "count": number}
                    for (component, group), number in counts(
                        live.filter(status=Unit.RESERVED)
                    ).items()
                ],
                "low": [
                    {
                        "component": component,
                        "group": group,
                        "count": free.get((component, group), 0),
                        "least": least,
                    }
                    for component, groups in setup.low_levels.items()
                    for group, least in groups.items()
                    if free.get((component, group), 0) < least
                ],
                "expiring": [
                    data.unit_data(unit, now)
                    for unit in live.filter(
                        status__in=(Unit.AVAILABLE, Unit.RESERVED),
                        expires_at__lte=soon,
                    ).order_by("expires_at", "pk")[:MOST]
                ],
                "expired": self.units()
                .filter(
                    status__in=(Unit.QUARANTINE, Unit.AVAILABLE, Unit.RESERVED),
                    expires_at__lte=now,
                )
                .count(),
                "waiting": live.filter(
                    status=Unit.QUARANTINE, donation__reactive=False
                ).count(),
                **(
                    {"reactive": self.reactive().count()}
                    if self.works_in_bank()
                    else {}
                ),
            }
        )


class UnitFilter(BaseModel):
    status: str = ""
    component: str = ""
    group: str = ""
    search: str = ""


class UnitViewSet(BloodbankViewSet):
    def list(self, request, *args, **kwargs):
        self.require("view", "manage", "confirm")
        wanted = UnitFilter.model_validate(request.query_params.dict())
        now = care_now()
        units = self.units()
        in_stock = (Unit.QUARANTINE, Unit.AVAILABLE, Unit.RESERVED)
        if wanted.status == "expired":
            units = units.filter(status__in=in_stock, expires_at__lte=now)
        elif wanted.status == "reactive":
            self.require("manage", "confirm")
            units = self.reactive()
        elif wanted.status:
            units = units.filter(status=wanted.status)
        elif not wanted.search:
            units = units.filter(status__in=in_stock)
        for name in ("component", "group"):
            if value := getattr(wanted, name):
                units = units.filter(**{name: value})
        if wanted.search:
            text = "".join(wanted.search.split()).upper()
            units = units.filter(
                Q(bag_number__contains=text) | Q(donation__number__contains=text)
            )
        rows = list(units.order_by("expires_at", "pk")[: MOST + 1])
        bank = self.works_in_bank()
        return Response(
            {
                "results": [
                    {
                        **data.unit_data(unit, now),
                        # Test results are only for those who work in the bank.
                        **({"reactive": unit.donation.reactive} if bank else {}),
                    }
                    for unit in rows[:MOST]
                ],
                "more": len(rows) > MOST,
            }
        )

    def create(self, request, *args, **kwargs):
        self.require("manage")
        donation = self.bank().receive(self.body(specs.ReceiveSpec))
        return Response(
            {"units": [str(u.external_id) for u in donation.units.order_by("pk")]}
        )

    def retrieve(self, request, *args, **kwargs):
        """The whole story of one bag, for the people of the blood bank."""
        self.require("view", "manage", "confirm")
        unit = get_object_or_404(
            self.units().select_related("reserved_for__patient", "donation__donor"),
            external_id=kwargs["external_id"],
        )
        now, setup = care_now(), self.setup_row()
        result = data.unit_data(unit, now)
        if not self.works_in_bank():
            return Response(result)
        donation = unit.donation
        events = unit.events.model.objects.filter(
            Q(unit=unit) | Q(donation=donation, unit__isnull=True)
        ).select_related("who", "request__patient")
        matches = unit.crossmatches.select_related(
            "unit", "sample__patient", "tested_by", "voided_by"
        ).order_by("-pk")
        return Response(
            {
                **result,
                "donation": {
                    **data.donation_data(donation, setup, request.user),
                    # Who gave blood is only for those who run the bank.
                    "donor": donation.donor.name
                    if donation.donor and self.may("manage")
                    else None,
                },
                "siblings": [
                    data.unit_data(other, now)
                    for other in donation.units.exclude(pk=unit.pk)
                    .select_related("donation")
                    .order_by("pk")
                ],
                "discard_reason": unit.discard_reason,
                "reserved_for": unit.reserved_for
                and {
                    "id": str(unit.reserved_for.external_id),
                    "patient": unit.reserved_for.patient.name,
                },
                "events": [
                    data.event_data(event) for event in events.order_by("at", "pk")
                ],
                "matches": [
                    {**data.match_data(m, now), "patient": m.sample.patient.name}
                    for m in matches
                ],
                "issues": data.issues_data(
                    data.issue_rows(Issue.objects.filter(unit=unit)),
                    self.facility,
                    setup,
                    now,
                    request.user,
                ),
            }
        )

    @action(detail=True, methods=["POST"])
    def tests(self, request, *args, **kwargs):
        self.require("manage")
        body = self.body(specs.ScreenSpec)
        bank = self.bank()
        unit = bank.unit(kwargs["external_id"])
        bank.screen(
            unit.donation,
            {key: value == "reactive" for key, value in body.results.items()},
            from_label=body.from_label,
            method=body.method,
        )
        return Response({"reactive": unit.donation.reactive})

    @action(detail=True, methods=["POST"])
    def correct(self, request, *args, **kwargs):
        self.require("manage")
        body = self.body(specs.CorrectSpec)
        bank = self.bank()
        unit = bank.unit(kwargs["external_id"])
        bank.correct_group(unit.donation, body.group, body.reason)
        return Response({})

    @action(detail=True, methods=["POST"])
    def confirm(self, request, *args, **kwargs):
        self.require("confirm")
        body = self.body(specs.GroupSpec)
        bank = self.bank()
        bank.release(bank.unit(kwargs["external_id"]).donation, body.group)
        return Response({})

    @action(detail=True, methods=["POST"])
    def discard(self, request, *args, **kwargs):
        self.require("manage")
        body = self.body(specs.ReasonSpec)
        bank = self.bank()
        bank.discard(bank.unit(kwargs["external_id"]), body.reason)
        return Response({})

    @action(detail=True, methods=["POST"])
    def storage(self, request, *args, **kwargs):
        self.require("manage")
        body = self.body(specs.StorageSpec)
        bank = self.bank()
        unit = bank.unit(kwargs["external_id"])
        unit.storage, unit.updated_by = body.storage, request.user
        unit.save()
        bank.log("moved", body.storage, unit=unit)
        return Response({})


class RequestViewSet(BloodbankViewSet):
    def requests(self):
        return data.request_rows(BloodRequest.objects.filter(facility=self.facility))

    def list(self, request, *args, **kwargs):
        """The blood bank sees every open request; others see the ones they made."""
        self.require("manage", "confirm", "request")
        rows = self.requests()
        if not self.works_in_bank():
            rows = rows.filter(Q(requested_by=request.user) | Q(doctor=request.user))
        given = Count(
            "issues",
            filter=Q(issues__returned_at__isnull=True)
            | Q(issues__started_at__isnull=False),
        )
        rows = rows.annotate(out=given)
        waiting = rows.filter(cancelled_at__isnull=True, out__lt=F("units"))
        recent = rows.exclude(cancelled_at__isnull=True, out__lt=F("units")).filter(
            modified_date__gte=care_now() - timedelta(days=30)
        )
        return Response(
            {
                "waiting": [
                    data.request_data(row)
                    for row in waiting.order_by("needed_by", "pk")[:MOST]
                ],
                "recent": [
                    data.request_data(row) for row in recent.order_by("-pk")[:50]
                ],
            }
        )

    def create(self, request, *args, **kwargs):
        body = self.body(specs.RequestSpec)
        encounter = self.visit(body.encounter)
        self.require_visit(encounter, "request")
        row = self.bank().ask(encounter, body)
        return Response({"id": str(row.external_id)})

    def retrieve(self, request, *args, **kwargs):
        """The work page: the patient's results and every bag that could be used."""
        self.require("manage", "confirm")
        row = get_object_or_404(self.requests(), external_id=kwargs["external_id"])
        now, setup = care_now(), self.setup_row()
        blood = PatientBlood(self.facility, row.patient)
        choices = (
            self.units()
            .filter(component=row.component)
            .filter(Q(status=Unit.AVAILABLE, expires_at__gt=now) | Q(reserved_for=row))
            .order_by("expires_at", "pk")[:MOST]
        )
        return Response(
            {
                **data.request_data(row),
                "blood": data.blood_data(blood, setup, now),
                "choices": [
                    data.choice_data(unit, row, blood, setup, now) for unit in choices
                ],
                "issues": data.issues_data(
                    data.issue_rows(row.issues.all()),
                    self.facility,
                    setup,
                    now,
                    request.user,
                ),
            }
        )

    @action(detail=True, methods=["POST"])
    def cancel(self, request, *args, **kwargs):
        body = self.body(specs.ReasonSpec)
        row = get_object_or_404(self.requests(), external_id=kwargs["external_id"])
        if not self.may("manage"):
            self.require_visit(row.encounter, "request")
        bank = self.bank()
        bank.cancel_request(bank.request(kwargs["external_id"]), body.reason)
        return Response({})

    def pair(self, bank, unit_id):
        return bank.request(self.kwargs["external_id"]), bank.unit(unit_id)

    @action(detail=True, methods=["POST"])
    def reserve(self, request, *args, **kwargs):
        self.require("manage")
        body, bank = self.body(specs.UnitChoice), self.bank()
        bank.reserve(*self.pair(bank, body.unit))
        return Response({})

    @action(detail=True, methods=["POST"])
    def unreserve(self, request, *args, **kwargs):
        self.require("manage")
        body, bank = self.body(specs.UnreserveSpec), self.bank()
        bank.unreserve(*self.pair(bank, body.unit), body.reason)
        return Response({})

    @action(detail=True, methods=["POST"])
    def issue(self, request, *args, **kwargs):
        self.require("manage")
        body, bank = self.body(specs.IssueSpec), self.bank()
        issue = bank.give_out(*self.pair(bank, body.unit), body)
        return Response(
            {"id": str(issue.external_id), "charge_problem": issue.charge_problem}
        )


class VisitViewSet(BloodbankViewSet):
    """One patient's blood, for the tab on the visit."""

    def patient_visit(self, *keys):
        encounter = self.visit(self.kwargs["external_id"])
        if not self.works_in_bank():
            self.require_visit(encounter, *keys)
        return encounter

    def retrieve(self, request, *args, **kwargs):
        encounter = self.patient_visit("view", "request", "give")
        now, setup = care_now(), self.setup_row()
        blood = PatientBlood(self.facility, encounter.patient)
        # Everything this patient was ever given here, not only in this visit.
        issues = data.issue_rows(
            Issue.objects.filter(
                unit__facility=self.facility, request__patient=encounter.patient
            )
        )[:MOST]
        requests = data.request_rows(
            BloodRequest.objects.filter(facility=self.facility, encounter=encounter)
        ).order_by("-pk")[:MOST]
        return Response(
            {
                "blood": data.blood_data(blood, setup, now),
                "requests": [data.request_data(row) for row in requests],
                "issues": data.issues_data(
                    issues, self.facility, setup, now, request.user
                ),
            }
        )

    @action(detail=True, methods=["POST"])
    def samples(self, request, *args, **kwargs):
        if not self.may("manage"):
            self.patient_visit("request", "give")
        encounter = self.visit(kwargs["external_id"])
        body = self.body(specs.SampleSpec)
        by = request.user
        if body.collected_by and body.collected_by != by.external_id:
            # The bank writes down who took a tube; others can only name themselves.
            self.require("manage")
            by = get_object_or_404(
                members(self.facility), external_id=body.collected_by
            )
        bank = self.bank()
        bank.open_visit(encounter)
        sample = bank.add_sample(encounter, body.number, body.collected_at, by)
        return Response({"id": str(sample.external_id)})


class SampleViewSet(BloodbankViewSet):
    @action(detail=True, methods=["POST"])
    def group(self, request, *args, **kwargs):
        self.require("manage")
        body, bank = self.body(specs.GroupSpec), self.bank()
        bank.test_group(bank.sample(kwargs["external_id"]), body.group)
        return Response({})


class GroupTestViewSet(BloodbankViewSet):
    model = GroupTest

    def result(self, bank):
        return bank.find(
            self.model.objects.filter(sample__facility=self.facility),
            self.kwargs["external_id"],
        )

    @action(detail=True, methods=["POST"])
    def void(self, request, *args, **kwargs):
        self.require("confirm")
        body, bank = self.body(specs.ReasonSpec), self.bank()
        bank.void(self.result(bank), body.reason)
        return Response({})

    @action(detail=True, methods=["POST"])
    def accept(self, request, *args, **kwargs):
        self.require("confirm")
        body, bank = self.body(specs.ReasonSpec), self.bank()
        bank.accept_group(self.result(bank), body.reason)
        return Response({})


class CrossMatchViewSet(GroupTestViewSet):
    model = CrossMatch
    # Only a group can be accepted from one sample.
    accept = None

    def create(self, request, *args, **kwargs):
        self.require("manage")
        body, bank = self.body(specs.MatchSpec), self.bank()
        match = bank.cross_match(
            bank.unit(body.unit),
            bank.sample(body.sample),
            compatible=body.compatible,
            method=body.method,
        )
        return Response({"id": str(match.external_id)})


class IssueViewSet(BloodbankViewSet):
    def list(self, request, *args, **kwargs):
        """Bags that are out and need someone's attention, and bags still out."""
        self.require("manage", "confirm")
        now = care_now()
        rows = Issue.objects.filter(unit__facility=self.facility).filter(
            Q(returned_at__isnull=True, ended_at__isnull=True)
            | Q(issued_at__gte=now - timedelta(days=7))
        )
        return Response(
            {
                "results": data.issues_data(
                    data.issue_rows(rows)[:MOST],
                    self.facility,
                    self.setup_row(),
                    now,
                    request.user,
                )
            }
        )

    def at_bedside(self):
        """The bag, for someone who may give blood to this very patient."""
        issue = get_object_or_404(
            Issue.objects.filter(unit__facility=self.facility).select_related(
                "request__encounter"
            ),
            external_id=self.kwargs["external_id"],
        )
        self.require_visit(issue.request.encounter, "give")
        bank = self.bank()
        return bank, bank.issue(self.kwargs["external_id"])

    @action(detail=True, methods=["POST"])
    def check(self, request, *args, **kwargs):
        body = self.body(specs.CheckSpec)
        bank, issue = self.at_bedside()
        bank.bedside_check(issue, body.bag_number)
        return Response({})

    @action(detail=True, methods=["POST"])
    def start(self, request, *args, **kwargs):
        bank, issue = self.at_bedside()
        bank.start(issue)
        return Response({})

    @action(detail=True, methods=["POST"])
    def end(self, request, *args, **kwargs):
        body = self.body(specs.EndSpec)
        bank, issue = self.at_bedside()
        bank.end(issue, body.given_ml)
        return Response({})

    @action(detail=True, methods=["POST"])
    def reaction(self, request, *args, **kwargs):
        body = self.body(specs.ReactionSpec)
        bank, issue = self.at_bedside()
        bank.react(issue, body)
        return Response({})

    # `return` is a word Python keeps for itself.
    @action(detail=True, methods=["POST"], url_path="return")
    def take_back(self, request, *args, **kwargs):
        self.require("manage")
        body, bank = self.body(specs.ReturnSpec), self.bank()
        issue = bank.issue(kwargs["external_id"])
        usable = bank.take_back(issue, body)
        return Response({"usable": usable, "charge_problem": issue.charge_problem})


class DonorViewSet(BloodbankViewSet):
    def donors(self):
        return Donor.objects.filter(facility=self.facility)

    def list(self, request, *args, **kwargs):
        self.require("manage")
        search = request.query_params.get("search", "").strip()
        donors = self.donors()
        if search:
            donors = donors.filter(
                Q(name__icontains=search) | Q(phone__icontains=search)
            )
        rows = list(donors.order_by("name", "pk")[: MOST + 1])
        today = localdate()
        return Response(
            {
                "results": [data.donor_data(row, today) for row in rows[:MOST]],
                "more": len(rows) > MOST,
            }
        )

    def save_donor(self, donor):
        body = self.body(specs.DonorSpec)
        if body.last_donation and body.last_donation > localdate():
            msg = "The last donation cannot be in the future"
            raise ValidationError(msg)
        for name, value in body.model_dump().items():
            setattr(donor, name, value)
        donor.updated_by = self.request.user
        donor.save()
        return Response(data.donor_data(donor, localdate()))

    def create(self, request, *args, **kwargs):
        self.require("manage")
        return self.save_donor(Donor(facility=self.facility, created_by=request.user))

    def update(self, request, *args, **kwargs):
        self.require("manage")
        bank = self.bank()
        return self.save_donor(bank.find(self.donors(), kwargs["external_id"]))


class ReportViewSet(BloodbankViewSet):
    def range(self):
        return specs.RangeSpec.model_validate(self.request.query_params.dict())

    def list(self, request, *args, **kwargs):
        """Numbers only."""
        self.require("manage", "confirm", "setup")
        days = self.range()
        return Response(report.summary(self.facility, days.start, days.end))

    @action(detail=False, methods=["GET"])
    def file(self, request, *args, **kwargs):
        """With patient names, so only for the people of the blood bank."""
        self.require("manage", "confirm")
        days = self.range()
        registers = {"issues": report.issue_register, "bags": report.bag_register}
        kind = request.query_params.get("kind")
        if kind not in registers:
            msg = "Choose a list"
            raise ValidationError(msg)
        rows = registers[kind](self.facility, days.start, days.end)
        return Response(
            {
                "name": f"blood-{kind}-{days.start}-to-{days.end}.csv",
                "text": report.to_csv(rows),
            }
        )
