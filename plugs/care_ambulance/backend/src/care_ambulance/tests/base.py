from datetime import timedelta

from care.emr.models import ChargeItemDefinition
from care.emr.resources.encounter.constants import StatusChoices
from care.security.permissions.charge_item import ChargeItemPermissions
from care.security.permissions.encounter import EncounterPermissions
from care.utils.time_util import care_now
from django.utils.timezone import localdate

from care_ambulance.models import CrewMember, Trip, TripPrice, Vehicle

VIEW, RUN = "can_view_ambulance", "can_run_ambulance_desk"
MANAGE = "can_manage_ambulance"
CHARGE = ChargeItemPermissions.can_create_charge_item.name
VISITS = EncounterPermissions.can_list_encounter.name


class AmbulanceFixtures:
    def build(self):
        self.facility = self.create_facility(
            user=self.create_user(), name="Our Hospital"
        )
        self.facility.refresh_from_db()
        self.root = self.facility.default_internal_organization
        self.desk = self.member([VIEW, RUN, CHARGE, VISITS])
        self.boss = self.member([VIEW, MANAGE])
        self.looker = self.member([VIEW])
        self.now = care_now()
        self.van = self.new_vehicle("KL 01 A 1")
        self.other_van = self.new_vehicle("KL 01 A 2")
        self.driver = self.new_crew()
        self.other_driver = self.new_crew()
        self.helper = self.new_crew(drives=False)

    def member(self, permissions=(), root=None):
        user = self.create_user()
        self.attach_role_facility_organization_user(
            root or self.root, user, self.create_role_with_permissions(permissions)
        )
        return user

    def new_vehicle(self, registration, facility=None, **extra):
        later = localdate() + timedelta(days=200)
        return Vehicle.objects.create(
            facility=facility or self.facility,
            registration=registration,
            **{
                "kind": "basic",
                "insurance_until": later,
                "fitness_until": later,
                "pollution_until": later,
                "service_due": later,
                "odometer": 1000,
                "equipment": ["Oxygen", "Stretcher"],
                **extra,
            },
        )

    def new_crew(self, drives=True, user=None, facility=None):
        user = user or self.member()
        CrewMember.objects.create(
            facility=facility or self.facility,
            user=user,
            may_drive=drives,
            licence_until=localdate() + timedelta(days=200) if drives else None,
        )
        return user

    def new_visit(self, facility=None, status=StatusChoices.in_progress.value):
        patient = self.create_patient(name="Linked Patient", year_of_birth=1980)
        patient.phone_number = "+919000000100"
        patient.save()
        facility = facility or self.facility
        facility.refresh_from_db()
        return self.create_encounter(
            patient,
            facility,
            facility.default_internal_organization,
            status,
            encounter_class="emer",
            status_history={"history": []},
        )

    def set_price(self, base=800, km=10, per_km=20, kind="basic", components=()):
        definition = ChargeItemDefinition.objects.create(
            facility=self.facility,
            title="Ambulance",
            slug=f"f-{self.facility.external_id}-{kind}",
            status="active",
            price_components=[
                {"monetary_component_type": "base", "amount": str(base)},
                *components,
            ],
        )
        return TripPrice.objects.create(
            facility=self.facility,
            kind=kind,
            charge_definition=definition,
            included_km=km,
            per_km=per_km,
        )

    def url(self, path, facility=None):
        facility = facility or self.facility
        return f"/api/care_ambulance/facility/{facility.external_id}/{path}"

    def send(self, user, method, path, data=None, code=200, facility=None):
        self.client.force_authenticate(user)
        response = getattr(self.client, method)(
            self.url(path, facility),
            data,
            **({} if method == "get" else {"format": "json"}),
        )
        self.assertEqual(response.status_code, code, response.content)
        return response.json() if "json" in response["Content-Type"] else response

    def call_data(self, **extra):
        return {
            "kind": "to_hospital",
            "urgency": "urgent",
            "caller_name": "Private Caller",
            "caller_phone": "+91 90000 00300",
            "patient_name": "Private Patient",
            "pickup": "Private Address",
            "reason": "Private Reason",
            **extra,
        }

    def call(self, code=200, **extra):
        return self.send(
            self.desk, "post", "trips/", self.call_data(**extra), code
        ).get("id")

    def plan(self, van=None, driver=None, helper=None, start=0, hours=2, **extra):
        """Times in hours from now."""
        start = care_now() + timedelta(hours=start)
        return {
            "vehicle": str((van or self.van).external_id),
            "driver": str((driver or self.driver).external_id),
            "helper": helper and str(helper.external_id),
            "start": start.isoformat(),
            "until": (start + timedelta(hours=hours)).isoformat(),
            **extra,
        }

    def do(self, trip, what, data=None, code=200, by=None):
        return self.send(
            by or self.desk, "post", f"trips/{trip}/{what}/", data or {}, code
        )

    def assign(self, trip, code=200, **plan):
        return self.do(trip, "assign", self.plan(**plan), code)

    def step(self, trip, step, odometer=None, code=200, by=None, **extra):
        data = {"step": step, "odometer": odometer, **extra}
        return self.do(trip, "step", data, code, by)

    def new_trip(self, **plan):
        trip = self.call()
        self.assign(trip, **plan)
        return trip

    def run_trip(self, trip=None, km=23, **plan):
        """A whole trip, from assigned to finished."""
        trip = trip or self.new_trip(**plan)
        start = Trip.objects.get(external_id=trip).vehicle.odometer
        self.step(trip, "left", start)
        for step in ("reached", "picked_up", "arrived"):
            self.step(trip, step)
        self.step(trip, "finished", start + km)
        return trip

    def row(self, trip):
        return Trip.objects.get(external_id=trip)

    def make_late(self, trip):
        """Its planned time is over, and it is still out."""
        row = self.row(trip)
        times = {
            "start": self.now - timedelta(hours=3),
            "until": self.now - timedelta(hours=1),
        }
        Trip.objects.filter(pk=row.pk).update(**times)
        row.crew.update(**times)
