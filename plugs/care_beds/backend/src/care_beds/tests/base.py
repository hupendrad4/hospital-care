from datetime import timedelta

from care.emr.models import ChargeItemDefinition, FacilityLocation
from care.emr.resources.encounter.constants import StatusChoices
from care.security.permissions.charge_item import ChargeItemPermissions
from care.security.permissions.encounter import EncounterPermissions
from care.security.permissions.location import FacilityLocationPermissions
from care.security.permissions.patient import PatientPermissions
from care.utils.time_util import care_now

from care_beds.models import BedCategory, LocationCategory
from care_beds.permissions import BedPermissions

CLINICAL = [
    EncounterPermissions.can_list_encounter.name,
    EncounterPermissions.can_read_encounter.name,
    EncounterPermissions.can_write_encounter.name,
    PatientPermissions.can_list_patients.name,
    ChargeItemPermissions.can_read_charge_item.name,
]
LOOK = [
    FacilityLocationPermissions.can_list_facility_locations.name,
    BedPermissions.can_view_bed_board.name,
]
EVERYTHING = [*CLINICAL, *LOOK, *[p.name for p in BedPermissions]]


class BedFixtures:
    def build(self):
        self.owner = self.create_user()
        self.facility = self.create_facility(user=self.owner)
        self.facility.refresh_from_db()
        self.root = self.facility.default_internal_organization
        self.nurse = self.member(EVERYTHING)
        self.reception = self.member([*LOOK, BedPermissions.can_book_bed.name])
        self.looker = self.member(LOOK)
        self.ward = self.location("Ward", form="wa", mode="kind")
        self.bed = self.location("B-1", parent=self.ward)
        self.other_bed = self.location("B-2", parent=self.ward)
        self.definition = self.price("General bed", 1500)
        self.category = self.new_category("General", self.definition)
        LocationCategory.objects.create(location=self.ward, category=self.category)
        self.encounter = self.new_encounter()
        self.now = care_now()
        self.client.force_authenticate(user=self.nurse)

    def member(self, permissions):
        user = self.create_user()
        self.attach_role_facility_organization_user(
            self.root, user, self.create_role_with_permissions(permissions)
        )
        return user

    def location(self, name, form="bd", mode="instance", parent=None):
        return FacilityLocation.objects.create(
            facility=self.facility,
            name=name,
            description="",
            status="active",
            operational_status="U",
            system_availability_status="available",
            form=form,
            mode=mode,
            parent=parent,
        )

    def price(self, title, amount):
        return ChargeItemDefinition.objects.create(
            facility=self.facility,
            title=title,
            slug=f"f-{self.facility.external_id}-{title.lower().replace(' ', '-')}",
            status="active",
            price_components=[
                {"monetary_component_type": "base", "amount": str(amount)}
            ],
            can_edit_charge_item=True,
        )

    def new_category(self, name, definition=None):
        return BedCategory.objects.create(
            facility=self.facility, name=name, charge_definition=definition
        )

    def new_encounter(self, name="Test Patient", phone="+919000000100"):
        patient = self.create_patient(name=name, year_of_birth=1980)
        patient.phone_number = phone
        patient.save()
        return self.create_encounter(
            patient,
            self.facility,
            self.root,
            StatusChoices.in_progress.value,
            encounter_class="imp",
            status_history={"history": []},
        )

    def url(self, path):
        return f"/api/care_beds/facility/{self.facility.external_id}/{path}"

    def post(self, path, data=None, code=200):
        response = self.client.post(self.url(path), data or {}, format="json")
        self.assertEqual(response.status_code, code, response.content)
        return response.json()

    def board(self, code=200, **params):
        response = self.client.get(self.url("board/"), params)
        self.assertEqual(response.status_code, code, response.content)
        return response.json()

    def state(self, bed=None, **params):
        bed = bed or self.bed
        return next(
            b for b in self.board(**params)["beds"] if b["id"] == str(bed.external_id)
        )

    def assign(self, bed=None, encounter=None, code=200, **kwargs):
        encounter = encounter or self.encounter
        with self.captureOnCommitCallbacks(execute=True):
            return self.post(
                f"beds/{(bed or self.bed).external_id}/assign/",
                {"encounter": str(encounter.external_id), **kwargs},
                code,
            )

    def core_assign(self, bed=None, encounter=None):
        """The request CARE's own admission form sends."""
        bed, encounter = bed or self.bed, encounter or self.encounter
        return self.client.post(
            f"/api/v1/facility/{self.facility.external_id}"
            f"/location/{bed.external_id}/association/",
            {
                "encounter": str(encounter.external_id),
                "status": "active",
                "start_datetime": care_now().isoformat(),
            },
            format="json",
        )

    def booking_data(self, start=None, days=2, **kwargs):
        start = start or self.now
        return {
            "patient_name": "Phone Booking",
            "phone_number": "+91 90000 00200",
            "start": start.isoformat(),
            "end": (start + timedelta(days=days)).isoformat(),
            **kwargs,
        }

    def book(self, bed=None, code=200, **kwargs):
        return self.post(
            f"beds/{(bed or self.bed).external_id}/book/",
            self.booking_data(**kwargs),
            code,
        )

    def leave(self, status="discharged", encounter=None):
        encounter = encounter or self.encounter
        url = f"/api/v1/encounter/{encounter.external_id}/"
        data = self.client.get(url, {"facility": str(self.facility.external_id)}).json()
        response = self.client.put(
            url,
            {
                "status": status,
                "encounter_class": "imp",
                "period": data["period"],
                "priority": data["priority"],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
