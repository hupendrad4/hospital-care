from datetime import timedelta
from decimal import Decimal

from care.emr.models import ChargeItem, ChargeItemDefinition, Invoice
from care.emr.resources.inventory.inventory_item.sync_inventory_item import (
    sync_inventory_item,
)
from care.security.permissions.charge_item import ChargeItemPermissions
from care.utils.time_util import care_now
from django.core.exceptions import ValidationError
from model_bakery import baker

from care_theatre.models import CaseEvent, CaseItem, TheatreNote
from care_theatre.tests.base import (
    ANAESTHESIA_NOTE,
    OPERATION_NOTE,
    TheatreTestBase,
)


class NoteTests(TheatreTestBase):
    def setUp(self):
        super().setUp()
        self.case = self.booked_case()
        self.advance(self.case["id"], "in_progress")
        self.notes = self.case_url(self.case["id"], "notes/")

    def draft(self, kind="operation", content=None):
        return self.post(
            self.notes, {"kind": kind, "content": content or OPERATION_NOTE}
        )

    def signed(self):
        note = self.draft()
        return self.post(f"{self.notes}{note['id']}/sign/", {"revision": 1})

    def test_both_kinds_can_be_signed(self):
        self.assertIsNotNone(self.signed()["signed_at"])
        note = self.draft("anaesthesia", ANAESTHESIA_NOTE)
        signed = self.post(f"{self.notes}{note['id']}/sign/", {"revision": 1})
        self.assertEqual(signed["signed_by"]["id"], str(self.surgeon.external_id))

    def test_signed_note_is_immutable_through_api_and_model(self):
        note = self.signed()
        url = f"{self.notes}{note['id']}/"
        change = {"revision": 1, "content": {**OPERATION_NOTE, "findings": "Changed"}}
        self.assertEqual(self.client.put(url, change, format="json").status_code, 409)
        self.assertEqual(self.client.delete(url).status_code, 405)
        self.post(f"{url}sign/", {"revision": 1}, 409)
        row = TheatreNote.objects.get(external_id=note["id"])
        row.content = {}
        with self.assertRaises(ValidationError):
            row.save()
        with self.assertRaises(ValidationError):
            row.delete()
        row.refresh_from_db()
        self.assertEqual(row.content["findings"], "Synthetic finding")

    def test_correction_is_a_separate_amendment(self):
        note = self.signed()
        url = f"{self.notes}{note['id']}/amend/"
        content = {**OPERATION_NOTE, "findings": "Corrected"}
        self.post(url, {"content": content}, 400)
        amendment = self.post(url, {"content": content, "reason": "Synthetic error"})
        self.assertEqual(amendment["amends"], note["id"])
        self.post(url, {"content": content, "reason": "Second open one"}, 409)
        self.post(f"{self.notes}{amendment['id']}/sign/", {"revision": 1})
        original = TheatreNote.objects.get(external_id=note["id"])
        self.assertEqual(original.content["findings"], "Synthetic finding")

    def test_draft_cannot_be_amended_and_incomplete_note_cannot_be_signed(self):
        note = self.draft(content={"findings": "Only this"})
        url = f"{self.notes}{note['id']}/"
        self.post(f"{url}amend/", {"content": OPERATION_NOTE, "reason": "No"}, 409)
        self.post(f"{url}sign/", {"revision": 1}, 400)

    def test_stale_revision_is_refused(self):
        note = self.draft()
        url = f"{self.notes}{note['id']}/"
        data = {"revision": 1, "content": {**OPERATION_NOTE, "findings": "New"}}
        self.assertEqual(self.client.put(url, data, format="json").status_code, 200)
        self.assertEqual(self.client.put(url, data, format="json").status_code, 409)
        self.post(f"{url}sign/", {"revision": 1}, 409)

    def test_second_primary_note_and_unknown_fields_are_refused(self):
        self.draft()
        self.post(self.notes, {"kind": "operation", "content": OPERATION_NOTE}, 409)
        self.post(self.notes, {"kind": "anaesthesia", "content": {"nope": "x"}}, 400)

    def test_events_are_append_only(self):
        event = CaseEvent.objects.first()
        event.reason = "Changed"
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()


class ItemTests(TheatreTestBase):
    def setUp(self):
        super().setUp()
        self.case = self.booked_case()
        self.items = self.case_url(self.case["id"], "items/")

    def test_items_need_a_started_case_and_implants_need_tracing(self):
        implant = {"kind": "implant", "name": "Synthetic mesh", "quantity": "1"}
        self.post(self.items, {**implant, "lot_number": "L1"}, 409)
        self.advance(self.case["id"], "in_progress")
        self.post(self.items, implant, 400)
        self.post(self.items, {**implant, "lot_number": "L1", "quantity": "0"}, 400)
        expired = str((care_now() - timedelta(days=3)).date())
        item = self.post(
            self.items, {**implant, "lot_number": "L1", "expiry_date": expired}
        )
        self.assertTrue(item["expired_when_used"])
        url = f"{self.items}{item['id']}/void/"
        self.post(url, {}, 400)
        self.assertIsNotNone(self.post(url, {"reason": "Synthetic"})["voided_at"])
        self.post(url, {"reason": "Again"}, 409)


class StockTests(TheatreTestBase):
    def setUp(self):
        super().setUp()
        self.case = self.booked_case()
        self.advance(self.case["id"], "in_progress")
        self.items = self.case_url(self.case["id"], "items/")
        self.stock = self.new_stock("Synthetic mesh", 5, price="900")
        self.data = {
            "kind": "implant",
            "stock": str(self.stock.external_id),
            "quantity": "2",
        }

    def left(self):
        self.stock.refresh_from_db()
        return self.stock.net_content

    def test_using_stock_lowers_it_and_charges(self):
        item = self.post(self.items, self.data)
        self.assertEqual(item["name"], "Synthetic mesh")
        self.assertEqual(item["lot_number"], "LOT-1")
        self.assertIsNotNone(item["expiry_date"])
        self.assertEqual(item["stock_location"], "Synthetic store")
        self.assertEqual(Decimal(item["price"]), Decimal(1800))
        self.assertEqual(self.left(), 3)
        charge = ChargeItem.objects.get()
        self.assertEqual(charge.encounter, self.encounter)
        self.assertEqual(charge.status, "billable")
        sync_inventory_item(inventory_item=self.stock)
        self.assertEqual(self.left(), 3)

    def test_more_than_the_stock_is_refused(self):
        self.post(self.items, {**self.data, "quantity": "6"}, 409)
        self.post(self.items, {**self.data, "quantity": "5"})
        self.post(self.items, {**self.data, "quantity": "1"}, 409)
        self.assertEqual(self.left(), 0)
        self.assertEqual(ChargeItem.objects.count(), 1)

    def test_removing_returns_stock_and_cancels_the_charge(self):
        item = self.post(self.items, self.data)
        self.post(f"{self.items}{item['id']}/void/", {"reason": "Not used"})
        self.assertEqual(self.left(), 5)
        self.assertEqual(ChargeItem.objects.get().status, "aborted")

    def test_item_on_a_final_bill_stays(self):
        item = self.post(self.items, self.data)
        charge = ChargeItem.objects.get()
        invoice = baker.make(
            Invoice,
            facility=self.facility,
            patient=charge.patient,
            account=charge.account,
            status="issued",
            charge_items=[charge.id],
        )
        ChargeItem.objects.update(paid_invoice=invoice, status="billed")
        url = f"{self.items}{item['id']}/void/"
        self.assertIn("final bill", str(self.post(url, {"reason": "No"}, 409)))
        self.assertEqual(self.left(), 3)
        self.assertIsNone(CaseItem.objects.get().voided_at)

    def test_free_item_has_no_charge_and_typed_item_leaves_stock(self):
        free = self.new_stock("Synthetic swab", 4, lot="S1")
        data = {**self.data, "kind": "consumable", "stock": str(free.external_id)}
        self.assertIsNone(self.post(self.items, data)["price"])
        typed = {"kind": "consumable", "name": "Vendor kit", "quantity": "1"}
        self.assertIsNone(self.post(self.items, typed)["stock_location"])
        self.post(self.items, {"kind": "consumable", "quantity": "1"}, 400)
        self.assertFalse(ChargeItem.objects.exists())
        self.assertEqual(self.left(), 5)

    def test_other_hospitals_and_unusable_stock_are_refused(self):
        other = self.create_facility(user=self.create_user())
        foreign = self.new_stock("Synthetic mesh", 5, facility=other)
        self.post(self.items, {**self.data, "stock": str(foreign.external_id)}, 404)
        no_lot = self.new_stock("Untraced", 5, lot="")
        data = {**self.data, "stock": str(no_lot.external_id)}
        self.post(self.items, data, 400)
        self.post(self.items, {**data, "serial_number": "SN-1"})

    def test_stock_list(self):
        self.new_stock("Synthetic swab", 0, lot="S1")
        get = lambda q="": self.client.get(self.url(f"stock/{q}"))  # noqa: E731
        rows = get().json()["results"]
        self.assertEqual([r["name"] for r in rows], ["Synthetic mesh"])
        self.assertEqual((rows[0]["available"], rows[0]["has_price"]), ("5", True))
        self.assertEqual(len(get("?search=mesh%20lot-1").json()["results"]), 1)
        self.assertEqual(get("?search=other").json()["results"], [])
        self.assertEqual(get("?location=nonsense").status_code, 400)
        viewer = self.member(
            self.create_role_with_permissions(["can_view_theatre_schedule"])
        )
        self.client.force_authenticate(viewer)
        self.assertEqual(get().status_code, 403)


class ChargeTests(TheatreTestBase):
    def setUp(self):
        super().setUp()
        self.definition = self.new_definition(self.facility)
        self.case = self.booked_case()
        self.url_ = self.case_url(self.case["id"], "charge/")
        self.data = {"charge_item_definition": self.definition.slug}

    def new_definition(self, facility):
        return baker.make(
            ChargeItemDefinition,
            facility=facility,
            slug=f"f-{facility.external_id}-surgery",
            title="Synthetic surgery",
            status="active",
            price_components=[{"monetary_component_type": "base", "amount": "1500"}],
        )

    def allow_billing(self):
        role = self.create_role_with_permissions(
            [ChargeItemPermissions.can_create_charge_item.name]
        )
        self.attach_role_facility_organization_user(self.root, self.surgeon, role)

    def test_completed_case_is_charged_once(self):
        self.advance(self.case["id"], "completed")
        self.post(self.url_, self.data, 403)
        self.allow_billing()
        result = self.post(self.url_, self.data)
        self.assertEqual(Decimal(result["charge_item"]["total_price"]), Decimal(1500))
        self.post(self.url_, self.data, 409)
        item = ChargeItem.objects.get()
        self.assertEqual(item.encounter, self.encounter)
        self.assertEqual(item.status, "billable")
        item.status = "entered_in_error"
        item.save()
        self.post(self.url_, self.data)

    def test_unfinished_case_or_foreign_definition_is_refused(self):
        self.allow_billing()
        self.post(self.url_, self.data, 409)
        self.advance(self.case["id"], "completed")
        other = self.create_facility(user=self.create_user())
        foreign = self.new_definition(other)
        self.post(self.url_, {"charge_item_definition": foreign.slug}, 404)
