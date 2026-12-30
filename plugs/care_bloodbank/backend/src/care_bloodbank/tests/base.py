from datetime import timedelta
from itertools import count

from care.emr.models import ChargeItemDefinition
from care.emr.resources.encounter.constants import StatusChoices
from care.security.permissions.encounter import EncounterPermissions
from care.utils.time_util import care_now
from django.db import transaction

from care_bloodbank.constants import MANDATORY_TESTS
from care_bloodbank.models import (
    CrossMatch,
    Donation,
    GroupTest,
    Issue,
    Price,
    Sample,
    Unit,
)

VISIT = [
    EncounterPermissions.can_read_encounter.name,
    EncounterPermissions.can_read_encounter_clinical_data.name,
]
VIEW = "can_view_bloodbank"
MANAGE = "can_manage_bloodbank_units"
CONFIRM = "can_confirm_bloodbank_checks"
REQUEST = "can_request_bloodbank_blood"
AUTHORISE = "can_authorise_bloodbank_blood"
GIVE = "can_give_bloodbank_blood"
SETUP = "can_setup_bloodbank"
CLEAN = dict.fromkeys(MANDATORY_TESTS, "non_reactive")
GOOD_RETURN = {
    "kept_cold": True,
    "unopened": True,
    "looks_normal": True,
    "thawed": False,
}


class BloodFixtures:
    def build(self):
        self.numbers = count(1)
        self.facility = self.create_facility(user=self.create_user())
        self.facility.refresh_from_db()
        self.root = self.facility.default_internal_organization
        self.tech = self.member([VIEW, MANAGE, CONFIRM])
        self.second = self.member([VIEW, MANAGE, CONFIRM])
        self.third = self.member([VIEW, MANAGE, CONFIRM])
        self.doctor = self.member([*VISIT, VIEW, REQUEST, AUTHORISE, GIVE])
        self.nurse = self.member([*VISIT, VIEW, REQUEST, GIVE])
        self.nurse2 = self.member([*VISIT, VIEW, REQUEST, GIVE])
        self.boss = self.member([VIEW, SETUP])
        self.plain = self.member([])
        self.encounter = self.new_visit()
        self.now = care_now()

    def member(self, permissions, root=None):
        user = self.create_user()
        self.attach_role_facility_organization_user(
            root or self.root, user, self.create_role_with_permissions(permissions)
        )
        return user

    def new_visit(self, name="Test Patient", root=None, **patient):
        person = self.create_patient(name=name, **{"year_of_birth": 1980, **patient})
        return self.create_encounter(
            person,
            self.facility,
            root or self.root,
            StatusChoices.in_progress.value,
            encounter_class="imp",
            status_history={"history": []},
        )

    def number(self, prefix):
        return f"{prefix}-{next(self.numbers)}"

    # Rows as if everything went well, for tests about what comes after.

    def new_unit(self, group="O+", component="red_cells", **fields):
        number = self.number("BAG")
        released = fields.pop("released", True)
        donation = Donation.objects.create(
            facility=self.facility,
            number=number,
            source="centre",
            source_name="Test Centre",
            licence="L-1",
            collected_at=self.now - timedelta(days=1),
            group=group,
            entered_by=self.tech,
            released_at=self.now if released else None,
            released_by=self.second if released else None,
        )
        return Unit.objects.create(
            **{
                "facility": self.facility,
                "donation": donation,
                "bag_number": number,
                "component": component,
                "group": group,
                "volume_ml": 250,
                "expires_at": self.now + timedelta(days=3),
                "status": "available" if released else "quarantine",
                **fields,
            }
        )

    def new_sample(self, encounter=None, by=None, **fields):
        encounter = encounter or self.encounter
        return Sample.objects.create(
            **{
                "facility": self.facility,
                "patient": encounter.patient,
                "encounter": encounter,
                "number": self.number("S"),
                "collected_at": self.now - timedelta(hours=1),
                "collected_by": by or self.nurse,
                **fields,
            }
        )

    def know_group(self, group, encounter=None):
        """Two samples, two collectors, two testers."""
        samples = []
        for nurse, tester in ((self.nurse, self.tech), (self.nurse2, self.second)):
            sample = self.new_sample(encounter, nurse)
            GroupTest.objects.create(sample=sample, group=group, tested_by=tester)
            samples.append(sample)
        return samples[-1]

    def new_match(self, unit, sample, compatible=True, **fields):
        return CrossMatch.objects.create(
            **{
                "unit": unit,
                "sample": sample,
                "compatible": compatible,
                "valid_until": self.now + timedelta(hours=40),
                "tested_by": self.tech,
                **fields,
            }
        )

    def price(self, component="red_cells", amount=1450):
        definition = ChargeItemDefinition.objects.create(
            facility=self.facility,
            title=f"Blood {component}",
            slug=f"f-{self.facility.external_id}-{component}",
            status="active",
            price_components=[
                {"monetary_component_type": "base", "amount": str(amount)}
            ],
            can_edit_charge_item=True,
        )
        Price.objects.create(
            facility=self.facility, component=component, definition=definition
        )
        return definition

    # Requests over the real addresses.

    def url(self, path, facility=None):
        facility = facility or self.facility
        return f"/api/care_bloodbank/facility/{facility.external_id}/{path}"

    def send(self, user, method, path, body=None, code=200):
        self.client.force_authenticate(user)
        extra = {} if method == "get" else {"format": "json"}
        response = getattr(self.client, method)(self.url(path), body, **extra)
        self.assertEqual(response.status_code, code, response.content)
        return response.json()

    def post(self, user, path, body=None, code=200):
        # Production undoes a refused request completely; so must the test.
        with transaction.atomic():
            return self.send(user, "post", path, body or {}, code)

    def bag_body(self, component="red_cells", days=20, **extra):
        return {
            "bag_number": self.number("NEW"),
            "component": component,
            "volume_ml": 250,
            "expires_at": (self.now + timedelta(days=days)).isoformat(),
            **extra,
        }

    def receive_body(self, *bags, **extra):
        return {
            "number": self.number("DON"),
            "source": "centre",
            "source_name": "Test Centre",
            "licence": "L-1",
            "collected_at": (self.now - timedelta(days=1)).isoformat(),
            "group": "O+",
            "bags": list(bags) or [self.bag_body()],
            **extra,
        }

    def receive(self, *bags, code=200, **extra):
        answer = self.post(self.tech, "units/", self.receive_body(*bags, **extra), code)
        return [Unit.objects.get(external_id=i) for i in answer.get("units", [])]

    def screen(self, unit, by=None, code=200, **results):
        return self.post(
            by or self.tech,
            f"units/{unit.external_id}/tests/",
            {"results": results or CLEAN, "from_label": True},
            code,
        )

    def confirm(self, unit, by=None, group="O+", code=200):
        return self.post(
            by or self.second,
            f"units/{unit.external_id}/confirm/",
            {"group": group},
            code,
        )

    def request_body(self, encounter=None, **extra):
        return {
            "encounter": str((encounter or self.encounter).external_id),
            "component": "red_cells",
            "units": 1,
            "urgency": "routine",
            "needed_by": (self.now + timedelta(hours=4)).isoformat(),
            "reason": "Low haemoglobin",
            "consent": True,
            "doctor": str(self.doctor.external_id),
            **extra,
        }

    def ask(self, encounter=None, by=None, code=200, **extra):
        return self.post(
            by or self.nurse, "requests/", self.request_body(encounter, **extra), code
        ).get("id")

    def reserve(self, request, unit, code=200):
        return self.post(
            self.tech,
            f"requests/{request}/reserve/",
            {"unit": str(unit.external_id)},
            code,
        )

    def issue_body(self, unit, **extra):
        return {
            "unit": str(unit.external_id),
            "bag_number": unit.bag_number,
            "taken_by": "Ward helper",
            "looks_normal": True,
            **extra,
        }

    def issue(self, request, unit, code=200, **extra):
        answer = self.post(
            self.tech,
            f"requests/{request}/issue/",
            self.issue_body(unit, **extra),
            code,
        )
        return Issue.objects.get(external_id=answer["id"]) if "id" in answer else answer

    def emergency(self, **extra):
        return {
            "reason": "Heavy bleeding",
            "doctor": str(self.doctor.external_id),
            "signed_request": True,
            **extra,
        }

    def given_out(self, group="O+", component="red_cells"):
        """A bag properly tested, matched, kept and given out."""
        sample = self.know_group(group)
        unit = self.new_unit(group, component)
        self.new_match(unit, sample)
        request = self.ask(component=component)
        self.reserve(request, unit)
        return self.issue(request, unit)

    def at_bed(self, issue, step, by, body=None, code=200):
        return self.post(by, f"issues/{issue.external_id}/{step}/", body, code)

    def check(self, issue, by, code=200, **extra):
        body = {
            "bag_number": issue.unit.bag_number,
            "name_confirmed": True,
            "second_id_confirmed": True,
            "group_and_expiry_confirmed": True,
            **extra,
        }
        return self.at_bed(issue, "check", by, body, code)

    def started(self, issue=None):
        issue = issue or self.given_out()
        self.check(issue, self.nurse)
        self.check(issue, self.nurse2)
        self.at_bed(issue, "start", self.nurse)
        issue.refresh_from_db()
        return issue

    def status(self, unit):
        return Unit.objects.get(pk=unit.pk).status
