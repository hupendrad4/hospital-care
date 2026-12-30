from contextlib import contextmanager
from datetime import datetime, time, timedelta
from unittest.mock import patch

from care.emr.models import (
    AllergyIntolerance,
    ChargeItemDefinition,
    Encounter,
    FacilityLocation,
    FacilityLocationEncounter,
)
from care.security.permissions.encounter import EncounterPermissions
from django.utils.timezone import localdate, make_aware

from care_kitchen.models import DietOrder, DietType, MealTime
from care_kitchen.permissions import KitchenPermissions

VIEW, UPDATE, ORDER, MANAGE = (p.name for p in KitchenPermissions)
VISITS = EncounterPermissions.can_list_encounter.name
CLINICAL = EncounterPermissions.can_read_encounter_clinical_data.name


def clock(hour, minute=0, days=0):
    day = localdate() + timedelta(days=days)
    return make_aware(datetime.combine(day, time(hour, minute)))


@contextmanager
def at(hour, minute=0, days=0):
    """The time as everyone sees it, also in saved dates."""
    now = clock(hour, minute, days)
    with (
        patch("django.utils.timezone.now", return_value=now),
        patch("care.utils.time_util.now", return_value=now),
    ):
        yield


class KitchenFixtures:
    def build(self):
        self.facility = self.new_facility()
        self.root = self.facility.default_internal_organization
        self.cook = self.member([VIEW, UPDATE])
        self.nurse = self.member([ORDER, VISITS, CLINICAL])
        self.boss = self.member([MANAGE])
        self.ward = self.location("Ward A", form="wa", mode="kind")
        self.other_ward = self.location("Ward B", form="wa", mode="kind")
        self.bed = self.location("A-1", parent=self.ward)
        self.other_bed = self.location("B-1", parent=self.other_ward)
        self.normal = self.diet("Normal")
        self.soft = self.diet("Soft")
        self.breakfast = self.meal("Breakfast", 8, 21)
        self.lunch = self.meal("Lunch", 13, 11)
        self.dinner = self.meal("Dinner", 20, 18)
        self.visit = self.admit("Asha Test", self.bed)

    def new_facility(self):
        facility = self.create_facility(user=self.create_user())
        facility.refresh_from_db()
        return facility

    def member(self, permissions, root=None):
        user = self.create_user()
        self.attach_role_facility_organization_user(
            root or self.root, user, self.create_role_with_permissions(permissions)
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

    def diet(self, name, facility=None):
        return DietType.objects.create(facility=facility or self.facility, name=name)

    def meal(self, name, serve, cutoff, facility=None):
        return MealTime.objects.create(
            facility=facility or self.facility,
            name=name,
            serve_time=time(serve),
            cutoff_time=time(cutoff),
        )

    def price(self, amount=120, facility=None):
        facility = facility or self.facility
        return ChargeItemDefinition.objects.create(
            facility=facility,
            title="Visitor meal",
            slug=f"f-{facility.external_id}-visitor-meal",
            status="active",
            price_components=[
                {"monetary_component_type": "base", "amount": str(amount)}
            ],
            can_edit_charge_item=True,
        )

    def admit(self, name, bed=None, encounter_class="imp", status="in_progress"):
        visit = self.create_encounter(
            self.create_patient(name=name, year_of_birth=1980),
            self.facility,
            self.root,
            status,
            encounter_class=encounter_class,
        )
        # As if admitted yesterday, whatever time a test pretends it is.
        Encounter.objects.filter(pk=visit.pk).update(created_date=clock(12, days=-1))
        if bed:
            self.put(visit, bed)
        return visit

    def put(self, visit, bed):
        """Move a patient, as CARE and care_beds do it."""
        FacilityLocationEncounter.objects.filter(
            encounter=visit, status="active"
        ).update(status="completed", end_datetime=clock(12))
        FacilityLocationEncounter.objects.bulk_create(
            [
                FacilityLocationEncounter(
                    encounter=visit,
                    location=bed,
                    status="active",
                    start_datetime=clock(0),
                )
            ]
        )

    def leave(self, visit=None, status="discharged"):
        # Without signals, as the list must not depend on them.
        Encounter.objects.filter(pk=(visit or self.visit).pk).update(status=status)

    def allergy(self, name, category="food", **extra):
        return AllergyIntolerance.objects.create(
            patient=self.visit.patient,
            encounter=self.visit,
            category=category,
            code={"display": name, "code": "1", "system": "test"},
            **{
                "clinical_status": "active",
                "verification_status": "confirmed",
                "criticality": "high",
                **extra,
            },
        )

    def url(self, path, facility=None):
        facility = facility or self.facility
        return f"/api/care_kitchen/facility/{facility.external_id}/{path}"

    def send(self, user, method, path, data=None, code=200):
        self.client.force_authenticate(user)
        response = getattr(self.client, method)(
            self.url(path), data, **({} if method == "get" else {"format": "json"})
        )
        self.assertEqual(response.status_code, code, response.content)
        return response.json()

    def newest(self, visit=None):
        order = DietOrder.objects.filter(encounter=visit or self.visit)
        order = order.order_by("pk").last()
        return order and str(order.external_id)

    def order(self, diet=None, visit=None, code=200, by=None, **extra):
        return self.send(
            by or self.nurse,
            "post",
            f"visits/{(visit or self.visit).external_id}/order/",
            {
                "diet": str((diet or self.normal).external_id),
                "choice": "vegetarian",
                "seen": self.newest(visit),
                **extra,
            },
            code,
        )

    def hold(self, code=200, **data):
        return self.send(
            self.nurse,
            "post",
            f"visits/{self.visit.external_id}/hold/",
            {
                k: v.isoformat() if isinstance(v, datetime) else v
                for k, v in data.items()
            },
            code,
        )

    def listing(self, meal=None, user=None, code=200, **params):
        params = {"meal": str((meal or self.lunch).external_id), **params}
        return self.send(user or self.cook, "get", "list/", params, code)

    def row(self, visit=None, **params):
        wanted = str((visit or self.visit).external_id)
        rows = self.listing(**params)["rows"]
        return next((row for row in rows if row["encounter"] == wanted), None)

    def mark_body(self, status, rows, meal=None, **extra):
        return {
            "day": str(localdate()),
            "meal": str((meal or self.lunch).external_id),
            "status": status,
            "trays": [{"encounter": r["encounter"], "seen": r["seen"]} for r in rows],
            **extra,
        }

    def mark(self, status, rows=None, code=200, **extra):
        rows = [self.row()] if rows is None else rows
        body = self.mark_body(status, rows, **extra)
        return self.send(self.cook, "post", "trays/", body, code)

    def ask_extra(self, code=200, **data):
        return self.send(
            self.nurse,
            "post",
            f"visits/{self.visit.external_id}/extra/",
            {
                "day": str(localdate()),
                "meal": str(self.lunch.external_id),
                "choice": "egg",
                **data,
            },
            code,
        )
