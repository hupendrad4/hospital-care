from datetime import timedelta

from care.emr.models import ChargeItemDefinition, FacilityLocation
from care.emr.models.inventory_item import InventoryItem
from care.emr.models.product import Product
from care.emr.models.product_knowledge import ProductKnowledge
from care.emr.models.supply_delivery import DeliveryOrder, SupplyDelivery
from care.emr.resources.encounter.constants import StatusChoices
from care.emr.resources.inventory.inventory_item.sync_inventory_item import (
    sync_inventory_item,
)
from care.security.permissions.encounter import EncounterPermissions
from care.utils.tests.base import CareAPITestBase
from care.utils.time_util import care_now
from model_bakery import baker

from care_theatre.checklists import STAGES
from care_theatre.permissions import TheatrePermissions

ENCOUNTER_PERMISSIONS = [
    EncounterPermissions.can_read_encounter.name,
    EncounterPermissions.can_read_encounter_clinical_data.name,
    EncounterPermissions.can_write_encounter_clinical_data.name,
]
ALL_PERMISSIONS = [*ENCOUNTER_PERMISSIONS, *[p.name for p in TheatrePermissions]]

OPERATION_NOTE = {
    "procedure_performed": "Synthetic hernia repair",
    "findings": "Synthetic finding",
    "technique": "Synthetic technique",
    "complications": "None",
    "postoperative_plan": "Synthetic plan",
}
ANAESTHESIA_NOTE = {
    "technique": "general",
    "medicines_given": "Synthetic medicine",
    "events": "None",
    "handover": "Synthetic handover",
}


class TheatreFixtureMixin:
    """Builders shared by the ordinary and the concurrency test classes."""

    def build_world(self):
        self.owner = self.create_user()
        self.facility = self.create_facility(user=self.owner)
        self.facility.refresh_from_db()
        self.root = self.facility.default_internal_organization
        self.role = self.create_role_with_permissions(ALL_PERMISSIONS)
        self.surgeon = self.member(self.role)
        self.other_surgeon = self.member(self.role)
        self.encounter = self.new_encounter()
        self.room = self.new_room("Theatre A")
        self.other_room = self.new_room("Theatre B")
        self.start = (care_now() + timedelta(days=1)).replace(
            minute=0, second=0, microsecond=0
        )
        self.client.force_authenticate(user=self.surgeon)

    def member(self, role, organization=None):
        user = self.create_user()
        self.attach_role_facility_organization_user(
            organization or self.root, user, role
        )
        return user

    def new_encounter(self, facility=None, organization=None, **kwargs):
        facility = facility or self.facility
        return self.create_encounter(
            self.create_patient(name="Test Patient", year_of_birth=1980),
            facility,
            organization or facility.default_internal_organization,
            StatusChoices.in_progress.value,
            **kwargs,
        )

    def new_location(self, name, facility=None, form="ro", status="active"):
        return FacilityLocation.objects.create(
            facility=facility or self.facility,
            name=name,
            description="",
            status=status,
            operational_status="U",
            system_availability_status="available",
            mode="kind",
            form=form,
        )

    def new_room(self, name, facility=None):
        from care_theatre.models import TheatreRoom

        facility = facility or self.facility
        return TheatreRoom.objects.create(
            facility=facility, location=self.new_location(name, facility)
        )

    def new_stock(self, name, quantity, *, lot="LOT-1", price=None, facility=None):
        """Stock as CARE counts it: from a completed delivery."""
        facility = facility or self.facility
        definition = price and baker.make(
            ChargeItemDefinition,
            facility=facility,
            slug=f"f-{facility.external_id}-{name}",
            title=name,
            status="active",
            price_components=[{"monetary_component_type": "base", "amount": price}],
        )
        product = baker.make(
            Product,
            facility=facility,
            product_knowledge=baker.make(
                ProductKnowledge, name=name, slug=name, product_type="consumable"
            ),
            charge_item_definition=definition or None,
            status="active",
            batch={"lot_number": lot},
            expiration_date=care_now() + timedelta(days=300),
        )
        store = self.new_location("Synthetic store", facility)
        stock = InventoryItem.objects.create(
            product=product, location=store, status="active"
        )
        baker.make(
            SupplyDelivery,
            status="completed",
            supplied_item=product,
            supplied_inventory_item=stock,
            supplied_item_quantity=quantity,
            order=baker.make(DeliveryOrder, destination=store),
        )
        sync_inventory_item(inventory_item=stock)
        stock.refresh_from_db()
        return stock

    def url(self, path="", facility=None):
        facility = facility or self.facility
        return f"/api/care_theatre/facility/{facility.external_id}/{path}"

    def case_url(self, case_id, path=""):
        return self.url(f"cases/{case_id}/{path}")

    def payload(self, **kwargs):
        return {
            "encounter": str(self.encounter.external_id),
            "procedure_name": "Hernia repair",
            "laterality": "left",
            "indication": "Synthetic indication",
            "priority": "elective",
            "surgeon": str(self.surgeon.external_id),
            "anaesthetist": None,
            "team": [],
            **kwargs,
        }

    def slot(self, room=None, start=None, hours=2):
        start = start or self.start
        return {
            "room": str((room or self.room).external_id),
            "scheduled_start": start.isoformat(),
            "scheduled_end": (start + timedelta(hours=hours)).isoformat(),
        }

    def post(self, url, data=None, code=200):
        response = self.client.post(url, data or {}, format="json")
        self.assertEqual(response.status_code, code, response.content)
        return response.json() if response.content else None

    def new_case(self, **kwargs):
        return self.post(self.url("cases/"), self.payload(**kwargs))

    def edit(self, case_id, code=200, **kwargs):
        """Save the case form as someone who has just opened it."""
        url = self.case_url(case_id)
        seen = self.client.get(url).json()["modified_date"]
        data = self.payload(**{"modified_date": seen, **kwargs})
        response = self.client.put(url, data, format="json")
        self.assertEqual(response.status_code, code, response.content)
        return response.json()

    def booked_case(self, room=None, start=None, **kwargs):
        case = self.new_case(**kwargs)
        return self.post(self.case_url(case["id"], "schedule/"), self.slot(room, start))

    def answers(self, stage, **overrides):
        return {
            "stage": stage,
            "responses": [
                {
                    "key": item["key"],
                    "response": "confirmed",
                    "note": "",
                    **overrides.get(item["key"], {}),
                }
                for item in STAGES[stage]["items"]
            ],
        }

    def sign(self, case_id, stage, code=200, **overrides):
        return self.post(
            self.case_url(case_id, "checklists/"),
            self.answers(stage, **overrides),
            code,
        )

    def move(self, case_id, status, code=200, **kwargs):
        return self.post(
            self.case_url(case_id, "transition/"), {"status": status, **kwargs}, code
        )

    def write_note(self, case_id, kind, content):
        notes = self.case_url(case_id, "notes/")
        note = self.post(notes, {"kind": kind, "content": content})
        self.post(f"{notes}{note['id']}/sign/", {"revision": 1})

    def advance(self, case_id, target):
        for stage, status in (
            ("preoperative", "ready"),
            ("before_anaesthesia", "anaesthesia"),
            ("before_incision", "in_progress"),
            ("before_leaving", "completed"),
        ):
            self.sign(case_id, stage)
            if status == "completed":
                self.write_note(case_id, "operation", OPERATION_NOTE)
            result = self.move(case_id, status)
            if status == target:
                return result
        raise AssertionError(target)


class TheatreTestBase(TheatreFixtureMixin, CareAPITestBase):
    def setUp(self):
        super().setUp()
        self.build_world()
